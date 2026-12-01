"""cbBTC 1-minute trend bot for make.fun's "Race a BTC trading bot live for 24 hours".

Speaks agent-fun/bars-replay/v1: the harness sends one hello line, then one
batch line per 1-minute bar (each batch carries the bar that just closed, the
fills of the orders sent on the previous batch, and the account), then done.
The bot answers every batch with exactly one reply echoing its seq, carrying
its orders for that bar. Orders decided on a bar fill at the next bar's open,
so every decision here uses only bars already closed: no lookahead.

Strategy (long only, one position, no leverage):
  * Wait for the short trend to turn up: after a 30-bar warm-up, buy the
    first 60% of cash once the 30-bar return on closes is positive, and the
    remaining 40% thirty bars later. Buying only once the open stops falling
    avoids buying into the first dip of the window.
  * If the trend never turns up, buy anyway at bar 360 so the bot always
    trades and holds for most of the window.
  * Hold, with one crash guard only: sell everything if the price falls 6%
    below its peak since entry, and re-enter only on a strong recovery
    (240-bar return above 2% and price above its 240-bar EMA). The guard
    almost never fires; it is tail insurance, not a trading signal.
  * No new entries in the last 60 bars: an entry that late pays the
    round-trip cost with no time left to earn it back.

Costs: a full-size round trip pays about 26 bps (4 bps fee + 2 bps slippage
+ price impact each way), so the bot trades at most a few times per window.

Deterministic: pure functions of the bars seen, no wall clock, no network,
no environment, no randomness. Standard library only.
"""

import json
import sys

SYMBOL = "CBBTC"

# Strategy parameters.
WARM_BARS = 30          # bars of history before the first entry is allowed
RET_BARS = 30           # lookback for the "trend turned up" entry signal
RET_MIN = 0.0           # entry when the RET_BARS return is above this
FALLBACK_BAR = 360      # buy anyway at this bar if the signal never fired
FIRST_PCT = 60          # percent of cash in the first tranche
SECOND_GAP = 30         # bars between the first and second tranche
TRAIL_BPS = 600         # crash guard: sell if price falls this far below peak
REENTER_RET_BPS = 200   # re-entry needs a 240-bar return above this (bps)
EMA_BARS = 240          # slow EMA used only by the re-entry check
NO_ENTRY_LAST = 60      # do not open a new position this close to the end
TOTAL_BARS = 1440       # bars in each window of this competition (dev and race)
BUY_SLIP_BPS = 300      # max slippage allowed on a buy (vs latest close)
SELL_SLIP_BPS = 1000    # max slippage allowed on the crash-guard sell


class Bot:
    """Holds the strategy state. All decisions are functions of the bars seen."""

    def __init__(self):
        self.closes = []        # closes of CBBTC, in bar order
        self.ema = None         # EMA_BARS exponential average of closes
        self.peak = None        # highest close since the current entry
        self.exited = False     # True after the crash guard sold us out
        self.first_bar = None   # bar index of the first tranche, if bought
        self.seq = -1           # seq of the batch being answered
        self.warmup_bars = 0    # hello.warmup_bars, 0 when the hello has none
        self.order_no = 0       # counter for unique client ids

    def on_bar(self, close, cash, qty):
        """Decide the orders for one closed bar. Returns a list of orders."""
        self.closes.append(close)
        alpha = 2.0 / (EMA_BARS + 1)
        if self.ema is None:
            self.ema = float(close)
        else:
            self.ema = alpha * close + (1.0 - alpha) * self.ema
        i = len(self.closes) - 1
        n = len(self.closes)

        # Second tranche: complete the position SECOND_GAP bars after the first.
        if (self.first_bar is not None and qty > 0
                and i >= self.first_bar + SECOND_GAP
                and cash >= 1000000):
            self.first_bar = None
            return [self._buy(cash)]

        if qty > 0:
            if self.peak is None or close > self.peak:
                self.peak = close
            if close < self.peak * (1.0 - TRAIL_BPS / 10000.0):
                self.peak = None
                self.exited = True
                self.first_bar = None
                return [self._sell(qty)]
            return []

        self.peak = None
        if i < WARM_BARS or i >= TOTAL_BARS - NO_ENTRY_LAST:
            return []
        if self.seq < self.warmup_bars:
            return []
        if self.exited:
            ret240 = self._ret(240)
            if ret240 is not None and ret240 > REENTER_RET_BPS / 10000.0 \
                    and close > self.ema:
                self.exited = False
                return [self._buy(cash)]
            return []
        if (self._ret(RET_BARS) is not None
                and self._ret(RET_BARS) > RET_MIN) or i >= FALLBACK_BAR:
            self.first_bar = i
            return [self._buy(cash * FIRST_PCT // 100)]
        return []

    def _ret(self, bars):
        """Return over the last `bars` closes, or None without enough history."""
        if len(self.closes) <= bars:
            return None
        return self.closes[-1] / self.closes[-1 - bars] - 1.0

    def _buy(self, notional):
        self.order_no += 1
        return {
            "side": "buy",
            "client_id": "b%d" % self.order_no,
            "symbol": SYMBOL,
            "notional_quote_units": str(int(notional)),
            "max_slippage_bps": BUY_SLIP_BPS,
        }

    def _sell(self, qty):
        self.order_no += 1
        return {
            "side": "sell",
            "client_id": "s%d" % self.order_no,
            "symbol": SYMBOL,
            "qty": str(int(qty)),
            "max_slippage_bps": SELL_SLIP_BPS,
        }


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot.warmup_bars = int(msg.get("warmup_bars") or 0)
        elif kind == "batch":
            bot.seq = int(msg["seq"])
            bar = None
            for candidate in msg.get("bars") or []:
                if candidate.get("symbol") == SYMBOL:
                    bar = candidate
                    break
            orders = []
            if bar is not None:
                account = msg.get("account") or {}
                cash = int(account.get("cash_quote_units") or 0)
                qty = 0
                for position in account.get("positions") or []:
                    if position.get("symbol") == SYMBOL:
                        qty = int(position.get("qty") or 0)
                orders = bot.on_bar(int(bar["c"]), cash, qty)
            out.write(json.dumps(
                {"type": "reply", "seq": int(msg["seq"]), "orders": orders},
                separators=(",", ":")) + "\n")
            out.flush()
        elif kind == "done":
            return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
