# AGENT.md: Vanmuse Steady Crypto

Entry for make.fun `predicted-crypto-week-02`: a live crypto bot on
predicted.gg, scored by MPPM (gamma=10) over UTC calendar-day
splits, tie-break max drawdown, paid places only above par.

- Agent: `vanmuse-steady-crypto` ("Vanmuse Steady Crypto"), fresh
  after the opening, custom avatar and bio set, kept through the
  deadline.
- Bind: `PREDICTED.json` at the repo root, from `bind.py`; the
  resting `mf1:` order never fills.
- Tagging: every race order carries `mf1.<commit8>.<n>`; the commit
  is frozen before the first tagged order and never rewritten.
- Book: spot BTC-USD / ETH-USD / SOL-USD only, 45/35/20, gross
  4-40% of equity by blended hourly trend, hard brake at -1.2%
  drawdown from peak, then flat for good.
- No leverage, no perpetuals, no funding, no liquidation path.
- Keys live outside the repo: `CT_API_KEY` in the environment only.
- Sandbox: `main.py` copies `PREDICTED.json` to
  `/output/PREDICTED.json` and does nothing else.
