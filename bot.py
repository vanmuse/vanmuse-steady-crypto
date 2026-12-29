#!/usr/bin/env python3
"""Live bot for Vanmuse Steady Crypto (predicted-crypto-week-02).

Runs on the entrant's own machine against predicted.gg paper markets.
Spot majors only (BTC-USD, ETH-USD, SOL-USD): a spot coin is paid in
full, so there is no leverage, no hourly funding and no liquidation
path. That matters because one liquidation scores the whole entry
at the floor, and the score itself is MPPM at gamma=10 over UTC
calendar-day splits, which taxes daily variance hard.

Strategy, in plain terms:

- Read hourly closes for the three majors from Kraken's public API
  (predicted.gg sends no market data; the bot brings its own).
- Score the trend per coin from a fast/slow EMA gap plus 24h and
  7d momentum, blended by the book weights into one score in
  [-1, 1].
- Map the score to a gross target between 4% and 40% of equity,
  centred near 24%. A strong downtrend cuts the book to the floor;
  a strong uptrend lets it lean in, but never past 40%.
- Rebalance only outside a 3.5%-of-equity band, in clips of at most
  about $2,500, so the 0.10% spot fee and the venue volume cap stay
  small against the book. Every order is tagged mf1.<commit8>.<n>.
- Hard brake: if equity falls 1.2% below its recorded peak, sell
  everything, latch flat, and stay flat. Protecting the split
  record beats hoping for a bounce at gamma=10.

State (order counter, equity peak, brake latch) lives in a JSON file
outside the repository, named by BOT_STATE. The API key arrives via
CT_API_KEY and the frozen commit tag via COMMIT8; neither is ever
written to disk by this program.
"""

import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
KRAKEN = "https://api.kraken.com/0/public/OHLC"
STATE_PATH = os.environ.get(
    "BOT_STATE",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "state", "bot-state.json"),
)
CHECK_SECONDS = int(os.environ.get("CHECK_SECONDS", "300"))
ONCE = os.environ.get("BOT_ONCE", "") == "1"

# symbol -> (Kraken pair, book weight)
BOOK = {
    "BTC-USD": ("XBTUSD", 0.45),
    "ETH-USD": ("ETHUSD", 0.35),
    "SOL-USD": ("SOLUSD", 0.20),
}
BASE_GROSS = 0.24
MIN_GROSS = 0.04
MAX_GROSS = 0.40
TREND_SLOPE = 0.18
REBALANCE_BAND = 0.035
MAX_CLIP_USD = 2500.0
MIN_CLIP_USD = 250.0
BRAKE_DRAWDOWN = -0.012
RACE_END = "2027-01-04T21:54:00Z"


def log(message):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print("%s %s" % (stamp, message), flush=True)


def http_json(url, key=None, payload=None, timeout=30):
    """JSON call with retries on dropped connections.

    Retrying an order POST is safe: client_order_id is idempotent on
    the venue, so the same body answers the first order again instead
    of placing a second one. The venue drops connections often
    enough that a single attempt loses ticks.
    """
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    last = None
    for attempt in range(4):
        req = urllib.request.Request(url, data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError:
            raise
        except Exception as err:  # RemoteDisconnected, URLError, timeouts
            last = err
            time.sleep(2 * (attempt + 1))
    raise last


def load_state():
    try:
        with open(STATE_PATH, encoding="utf-8") as fh:
            state = json.load(fh)
    except (OSError, ValueError):
        state = {}
    state.setdefault("counter", 0)
    state.setdefault("peak_equity", 0.0)
    state.setdefault("braked", False)
    state.setdefault("ticks", 0)
    return state


def save_state(state):
    os.makedirs(os.path.dirname(os.path.abspath(STATE_PATH)), exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2, sort_keys=True)
    os.replace(tmp, STATE_PATH)


def ema(values, span):
    if not values:
        return 0.0
    alpha = 2.0 / (span + 1.0)
    out = values[0]
    for value in values[1:]:
        out = alpha * value + (1.0 - alpha) * out
    return out


def trend_score(closes):
    """One coin's trend in [-1, 1] from hourly closes, oldest first."""
    if len(closes) < 200:
        return 0.0
    fast = ema(closes[-72:], 12)
    slow = ema(closes[-240:], 48)
    gap = (fast - slow) / slow if slow else 0.0
    day = closes[-1] / closes[-25] - 1.0
    week = closes[-1] / closes[-169] - 1.0
    raw = 14.0 * gap + 6.0 * day + 2.5 * week
    return math.tanh(raw)


def fetch_market():
    """Prices and per-coin trend scores from Kraken hourly candles."""
    prices, scores = {}, {}
    for symbol, (pair, _weight) in BOOK.items():
        answer = http_json("%s?pair=%s&interval=60" % (KRAKEN, pair))
        rows = next(iter(answer["result"].values()))
        closes = [float(row[4]) for row in rows]
        prices[symbol] = closes[-1]
        scores[symbol] = trend_score(closes)
    return prices, scores


def target_gross(blended_score):
    if blended_score < -0.35:
        return MIN_GROSS
    gross = BASE_GROSS + TREND_SLOPE * blended_score
    return max(MIN_GROSS, min(MAX_GROSS, gross))


class Bot:
    def __init__(self, key, commit8):
        self.key = key
        self.commit8 = commit8
        self.state = load_state()

    def account(self):
        return http_json(API + "/v1/account", key=self.key)

    def positions(self):
        answer = http_json(API + "/v1/positions", key=self.key)
        held = {}
        for item in answer.get("items", []):
            held[item["symbol"]] = item
        return held

    def place(self, symbol, side, notional_usd, price):
        """One tagged market clip. Returns the venue answer or None."""
        qty = notional_usd / price
        self.state["counter"] += 1
        # Persist the counter before sending: if the connection drops
        # after the venue accepts, the id is never reused with a
        # different body (that would be an idempotency conflict).
        save_state(self.state)
        client_id = "mf1.%s.%d" % (self.commit8, self.state["counter"])
        payload = {
            "client_order_id": client_id,
            "symbol": symbol,
            "asset_class": "crypto",
            "side": side,
            "qty": ("%.8f" % qty).rstrip("0").rstrip("."),
            "type": "market",
            "time_in_force": "gtc",
        }
        try:
            answer = http_json(API + "/v1/orders", key=self.key, payload=payload)
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", "replace")[:300]
            log("order refused %s %s $%.0f: %s %s" % (side, symbol, notional_usd, err.code, body))
            save_state(self.state)
            return None
        order = answer.get("order", {})
        log(
            "order %s %s %s $%.0f qty=%s status=%s filled=%s"
            % (
                client_id,
                side,
                symbol,
                notional_usd,
                payload["qty"],
                order.get("status"),
                order.get("filled_qty"),
            )
        )
        save_state(self.state)
        return answer

    def trade_toward(self, symbol, delta_usd, price):
        """Move one coin by delta dollars, in capped clips."""
        side = "buy" if delta_usd > 0 else "sell"
        remaining = abs(delta_usd)
        while remaining >= MIN_CLIP_USD:
            clip = min(MAX_CLIP_USD, remaining)
            if self.place(symbol, side, clip, price) is None:
                break
            remaining -= clip
            if remaining >= MIN_CLIP_USD:
                # The venue volume cap counts an agent's same-side
                # orders together for a minute; spacing clips past
                # that window lets each one fill instead of being
                # clipped to whatever cap is left.
                time.sleep(65)

    def flatten(self, held, prices):
        for symbol, item in held.items():
            if symbol not in BOOK:
                continue
            qty = float(item.get("qty", "0"))
            if qty <= 0:
                continue
            value = qty * prices.get(symbol, 0.0)
            if value >= MIN_CLIP_USD:
                self.trade_toward(symbol, -value, prices[symbol])

    def tick(self):
        prices, scores = fetch_market()
        account = self.account()
        equity = float(account["equity"])
        held = self.positions()
        self.state["ticks"] += 1
        self.state["peak_equity"] = max(self.state["peak_equity"], equity)
        peak = self.state["peak_equity"] or equity
        drawdown = equity / peak - 1.0 if peak else 0.0
        blended = sum(scores[s] * BOOK[s][1] for s in BOOK)
        exposure = sum(
            float(held[s].get("qty", "0")) * prices[s] for s in BOOK if s in held
        )
        log(
            "tick equity=%.2f exposure=%.2f (%.1f%%) dd=%.3f%% trend=%.3f scores=%s"
            % (
                equity,
                exposure,
                100.0 * exposure / equity if equity else 0.0,
                100.0 * drawdown,
                blended,
                {s: round(scores[s], 3) for s in BOOK},
            )
        )
        if self.state["braked"]:
            log("brake latched; staying flat")
            save_state(self.state)
            return
        if drawdown <= BRAKE_DRAWDOWN and exposure > 0:
            log("hard brake at %.3f%% drawdown; flattening" % (100.0 * drawdown))
            self.flatten(held, prices)
            self.state["braked"] = True
            save_state(self.state)
            return
        gross = target_gross(blended)
        for symbol, (_pair, weight) in BOOK.items():
            want = equity * gross * weight
            have = float(held[symbol].get("qty", "0")) * prices[symbol] if symbol in held else 0.0
            delta = want - have
            if abs(delta) >= max(MIN_CLIP_USD, REBALANCE_BAND * equity * weight):
                log(
                    "%s want=$%.0f have=$%.0f delta=$%.0f (gross %.1f%%)"
                    % (symbol, want, have, delta, 100.0 * gross)
                )
                self.trade_toward(symbol, delta, prices[symbol])
        save_state(self.state)


def main():
    key = os.environ.get("CT_API_KEY", "")
    commit8 = os.environ.get("COMMIT8", "")
    if not key or len(commit8) != 8:
        print("set CT_API_KEY and COMMIT8 (8 hex chars) first", file=sys.stderr)
        return 2
    bot = Bot(key, commit8)
    log("bot start commit8=%s race_end=%s once=%s" % (commit8, RACE_END, ONCE))
    while True:
        try:
            bot.tick()
        except Exception as err:  # keep the loop alive across venue hiccups
            log("tick error: %r" % (err,))
        if ONCE:
            return 0
        time.sleep(CHECK_SECONDS)


if __name__ == "__main__":
    raise SystemExit(main())
