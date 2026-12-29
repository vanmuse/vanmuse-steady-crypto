#!/usr/bin/env python3
"""Sandbox entrypoint for the predicted-crypto-week-02 entry.

The make.fun grader runs this file offline, twice, and compares the
bytes it leaves behind. Its single job is to hand the bind record to
the scorer: copy PREDICTED.json from beside this file (mounted at
/bot in the sandbox) into /output/PREDICTED.json, byte for byte.

The live trading bot is bot.py. It runs on the entrant's own machine
against predicted.gg and is never executed by the sandbox.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MAX_BIND_BYTES = 16384

# The live strategy in one place, mirrored by bot.py. Spot majors
# only: no leverage, no funding, no liquidation path. Gross exposure
# is deliberately modest because the score is MPPM at gamma=10,
# which taxes daily variance hard; a steady small book that stays
# above par beats a loud book that swings through it.
STRATEGY_PLAN = {
    "venue": "predicted.gg",
    "asset_class": "crypto",
    "instruments": ["BTC-USD", "ETH-USD", "SOL-USD"],
    "weights": {"BTC-USD": 0.45, "ETH-USD": 0.35, "SOL-USD": 0.20},
    "target_gross": 0.24,
    "max_gross": 0.40,
    "min_gross": 0.04,
    "drawdown_brake": -0.012,
    "rebalance_band": 0.035,
    "check_seconds": 300,
}


def source_path():
    """Where the committed bind record sits at grade time.

    In the sandbox the repository is mounted at /bot, so the record
    is /bot/PREDICTED.json. Locally it sits beside this file. Both
    spellings name the same committed bytes.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    local = os.path.join(here, "PREDICTED.json")
    if os.path.exists(local):
        return local
    return "/bot/PREDICTED.json"


def read_bind_record(path):
    """Read and sanity-check the bind record before handing it over."""
    with open(path, "rb") as fh:
        raw = fh.read()
    if len(raw) > MAX_BIND_BYTES:
        raise ValueError("PREDICTED.json exceeds the 16 KiB bind cap")
    record = json.loads(raw.decode("utf-8"))
    if not isinstance(record, dict):
        raise ValueError("PREDICTED.json must hold a JSON object")
    if "handle" not in record and "receipt" not in record:
        raise ValueError("PREDICTED.json carries neither handle nor receipt")
    order = record.get("order") or {}
    nonce = str(order.get("client_order_id", ""))
    if nonce and not nonce.startswith("mf1:"):
        raise ValueError("bind order does not carry an mf1: nonce")
    return raw


def main():
    raw = read_bind_record(source_path())
    os.makedirs("/output", exist_ok=True)
    # Write the exact committed bytes: the grader runs this twice and
    # requires byte-identical output, so nothing here may depend on
    # the clock, the environment, or dict ordering.
    with open("/output/PREDICTED.json", "wb") as fh:
        fh.write(raw)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
