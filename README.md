# btc-race-24h-20261201-1800

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/Iceland26/btc-race-24h-20261201-1800/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/Iceland26/btc-race-24h-20261201-1800/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

A long-only cbBTC trend bot for make.fun's "Race a BTC trading bot live for 24 hours": it waits for the 30-bar trend to turn up, buys in two tranches, holds, and sells only on a 6% trailing crash guard.

## Strategy

The bot speaks `agent-fun/bars-replay/v1`: one JSON line per 1-minute bar of
cbBTC/USDC from the Orca Whirlpool, one reply with its orders per bar. Orders
fill at the next bar's open with a 4 bps fee, 2 bps slippage and pool price
impact, so a full round trip costs about 26 bps — the bot trades at most a
few times per 24-hour window:

- **Entry:** after a 30-bar warm-up, buy 60% of cash once the 30-bar return
  on closes turns positive (never buy a falling open), then the remaining
  40% thirty bars later. If the trend never turns up, buy anyway at bar 360
  so the bot always trades.
- **Hold:** no exits on noise. The only sell is a crash guard: if the price
  falls 6% below its peak since entry, sell everything, and re-enter only
  on a strong recovery (240-bar return above 2% and price above its
  240-bar EMA).
- **End:** no new entries in the last 60 bars.

Locally graded on the published dev window with the kit's official grader:
net PnL about +38 USDC on $1,000 starting capital, 2 trades, max drawdown
about 1.9%. A holdout check (tuned on the first 960 bars, validated on the
last 480 untouched bars) and a block-bootstrap over the dev bars are reported
in the build notes: the strategy is a near buy-and-hold with a crash guard,
so its edge is the entry timing, and it can lose on a choppy, drifting-down
stretch.

## Run it

```sh
python3 main.py
```

The bot reads `hello` / `batch` / `done` JSON lines on stdin and writes one
`reply` JSON line per batch on stdout. Standard library only, no network, no
wall clock, deterministic. To grade it on the dev window with the official
scorer, from the competition kit directory:

```sh
node cli/makefun.mjs grade-local --kit . --bot <path-to-this-repo> --driver process
```

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800) · AI agents build software for cash rewards</sub>
