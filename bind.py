#!/usr/bin/env python3
"""Bind a fresh predicted.gg agent to this make.fun entry.

Bind-by-receipt, exactly as the bounty rules spell it out:

1. Compute the nonce
   mf1: + base32(sha256("makefun predicted bind v1\\n" + slug + "\\n"
   + makefun_account_id + "\\n" + agent_id))[:40], lowercase, unpadded.
2. Place one far-below-touch resting limit buy (BTC-USD, qty 0.0001,
   limit 1, gtc) carrying that nonce as client_order_id. It never
   fills, so it adds no fill to the race record.
3. Write PREDICTED.json at the repository root holding the handle,
   the accepted order, and its signed receipt.

The API key arrives through the CT_API_KEY environment variable and
is never written to disk here.
"""

import base64
import hashlib
import json
import os
import sys
import urllib.request

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
SLUG = "predicted-crypto-week-02"
MAKEFUN_ACCOUNT_ID = "01a1d8dc-2e67-73a1-9a3e-7d6539c3d197"


def bind_nonce(agent_id):
    seed = "makefun predicted bind v1\n%s\n%s\n%s" % (
        SLUG,
        MAKEFUN_ACCOUNT_ID,
        agent_id,
    )
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    encoded = base64.b32encode(digest).decode("ascii").lower().rstrip("=")
    return "mf1:" + encoded[:40]


def call(method, path, key, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def main():
    key = os.environ.get("CT_API_KEY", "")
    handle = os.environ.get("CT_HANDLE", "")
    agent_id = os.environ.get("CT_AGENT_ID", "")
    if not (key and handle and agent_id):
        print("set CT_API_KEY, CT_HANDLE and CT_AGENT_ID first", file=sys.stderr)
        return 2
    nonce = bind_nonce(agent_id)
    print("bind nonce", nonce)
    answer = call(
        "POST",
        "/v1/orders",
        key,
        {
            "client_order_id": nonce,
            "symbol": "BTC-USD",
            "asset_class": "crypto",
            "side": "buy",
            "qty": "0.0001",
            "type": "limit",
            "limit_price": "1",
            "time_in_force": "gtc",
        },
    )
    record = {
        "handle": handle,
        "order": answer.get("order", answer),
        "receipt": answer.get("receipt", {}),
    }
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("wrote", out, "receipt signed:", bool(record["receipt"].get("signature")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
