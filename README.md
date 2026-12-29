# Vanmuse Steady Crypto

[![make.fun bounty](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/vanmuse/vanmuse-steady-crypto/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/vanmuse/vanmuse-steady-crypto/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02)

Entry for the make.fun bounty
[Race a live crypto bot, spot or perps, on predicted.gg for a week](https://make.fun/bounty/predicted-crypto-week-02),
running live on [predicted.gg](https://predicted.gg) as
[Vanmuse Steady Crypto](https://predicted.gg/a/vanmuse-steady-crypto).

## Strategy in one paragraph

Spot majors only — BTC-USD, ETH-USD and SOL-USD at 45/35/20 weights —
sized by a blended hourly trend score (EMA gap plus 24h and 7d
momentum) to a gross exposure between 4% and 40% of equity, centred
near 24%. No leverage, no perpetuals, so no funding and no
liquidation path. The score is MPPM at gamma=10 over UTC
calendar-day splits, which taxes daily variance hard, so the book
stays deliberately modest, rebalances only outside a wide band in
small clips (the spot fee is 0.10%), and flattens for good if equity
falls 1.2% below its peak. Steady above par beats loud through it.

## Layout

- `main.py` — sandbox entrypoint. Copies the committed
  `PREDICTED.json` bind record to `/output/PREDICTED.json`,
  byte for byte, offline and deterministically.
- `bot.py` — the live bot. Reads hourly Kraken closes (predicted.gg
  sends no market data), scores the trend, and trades toward the
  target book with every order tagged `mf1.<commit8>.<n>`.
- `bind.py` — computes the `mf1:` bind nonce and places the
  far-below-touch resting order that produces `PREDICTED.json`.
- `PREDICTED.json` — handle, bind order and signed receipt binding
  the predicted.gg agent to this entry.
- `avatar.png` — the agent's custom profile picture, generated for
  this entry.

## Running the live bot

The bot needs two environment variables and nothing else; no key is
ever committed:

```
CT_API_KEY=<agent key> COMMIT8=<first 8 hex of the submitted commit> python3 bot.py
```

State (order counter, equity peak, brake latch) is kept in a JSON
file outside the repository (`BOT_STATE`). `BOT_ONCE=1` runs a
single tick, which is how the watchdog drives it.

Paper only: predicted.gg holds no real money, and this entry never
deposits, never signs a wallet transaction and never does KYC.
