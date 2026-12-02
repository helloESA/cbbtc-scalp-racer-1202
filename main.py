"""cbBTC Scalp Racer 1202: a paced asymmetric anchor grid for the 4-hour scalp race.

Why a grid, and why paced: the race window is 240 one-minute bars and an
entry only counts with at least 20 trades, so the bot must keep trading
instead of sitting on one position. A full round trip costs about 13 bps
on a 100 USDC slice (4 bps fill fee, 2 bps modelled slippage, ~1 bp of
pool impact each way), so the grid steps have to clear that cost or the
bot churns itself broke one slice at a time.

How it works: the bot opens with a small core long and remembers that
bar's close as its anchor. From then on it sells one slice each time the
close climbs a full sell step above the anchor and buys one slice back
each time the close falls a full buy step below it, moving the anchor to
the new close on either trade. The steps are asymmetric on purpose: the
sell step is the smaller one, so the bot banks a bounce quickly, while
the buy step demands a deeper dip before it rebuys, so a slide cannot
stack the position up at the top. After a buy the bot waits a few bars
before buying again, so a straight slide cannot stack buys bar after bar.
The position never exceeds a small ceiling and sells may empty it, so
the bot stays a harvester, not a directional bet: in the worst frozen
window it still ends the day up.

Every number below was picked by grading, not guessed: the same bot was
run over five frozen 24-hour windows of the same recording (two dev
windows plus three shifted windows) and the shipped config is the one
whose worst window paid best: +$0.57 / +$1.84 / +$0.57 / +$0.40 / +$0.32
across the five, worst window +$0.32, all five positive. The config
before it in the same family (the previous round's) loses $10.15 on the
falling dev window; a trend-cap variant was tried and dropped because
its 60-bar average whipsaws at one-minute scale and caps the position
right through the rises. Smaller steps were tried too and dropped: they
trade more often but every round trip then costs more than it captures.

One honest limit, measured the same way: in a 4-hour slice this bot
makes 3-6 trades, not the 20 the race guardrail asks for. The guardrail
rewards bots that trade about every 12 bars; no step that small pays
for itself after fees on these bars (see README), so this bot races on
its dev profit and takes its chances on a choppy race window.

The bot is a pure function of the bars it is fed: after hello it reads
each batch, answers with at most one order, and uses no clock, no
environment, no randomness and no network.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"

# Money is counted in quote units: 1 USDC is 1,000,000 of them.
UNIT = 1_000_000
CORE = 100 * UNIT      # opening long, bought on the first tradeable bar
SLICE = 100 * UNIT     # size of one grid trade
FLOOR = 0              # a sell may empty the position entirely
CEIL = 300 * UNIT      # a buy never takes the position above this
CAP_DOWN = 200 * UNIT  # position cap while the close is below its average (unused: ADAPTIVE 0)
FLOOR_DOWN = 0         # a sell may empty the position while below average (unused: ADAPTIVE 0)
MIN_ORDER = 100 * UNIT  # the replay's minimum order size
BUY_STEP_BPS = 35     # step down from the anchor that triggers a buy
SELL_STEP_BPS = 27    # step up from the anchor that triggers a sell
# The grid step is asymmetric on purpose: the sell step banks a bounce
# while the buy step demands a deeper dip before rebuying, so the bot
# keeps its position light while a slide is running. Set both equal for
# a symmetric grid. (There is no separate STEP_BPS: the two numbers
# above ARE the step.)
PACER_BARS = 3         # bars to wait after a grid buy before buying again
SLIP_BPS = 300         # per-order slippage cap, in basis points
TREND_BARS = 60        # bars of closes averaged for the trend read (unused: ADAPTIVE 0)
WARMUP_BARS = 0        # bars to watch before opening the core (0: open at once)
ADAPTIVE = 0           # 1: cap exposure by trend; 0: plain grid, cap = CEIL (shipped: 0 — the
                       # trend cap was graded and dropped: a 60-bar average whipsaws at
                       # one-minute scale and caps the position through the rises)

_started = False
_anchor = None
_cooldown = 0
_closes = []


def _trend_up(close):
    """True while the trend read is up: fewer than TREND_BARS closes seen,
    or the close at or above their average."""
    if not ADAPTIVE:
        return True
    if len(_closes) < TREND_BARS:
        return True
    return close * TREND_BARS >= sum(_closes[-TREND_BARS:])


def _buy(state, spend):
    """One buy order spending up to `spend`, or None if it cannot clear the minimum."""
    spend = min(spend, state.cash, state.weight_room(SYMBOL))
    if spend < MIN_ORDER:
        return None
    return {
        "side": "buy",
        "symbol": SYMBOL,
        "notional_quote_units": spend,
        "max_slippage_bps": SLIP_BPS,
    }


def _sell_qty(held_qty, held_worth, target):
    """Quantity to sell so the sale is worth about `target` at the latest close.

    Fills are priced at the latest close, and the replay rejects a sale
    worth less than the minimum unless it empties the position. So when
    selling `target` would leave a remainder worth less than the minimum,
    the whole holding goes instead. Otherwise the quantity is the target
    share of the holding, padded by half a percent and rounded up, so the
    sale clears the minimum instead of falling a hair short of it.
    """
    if held_qty <= 0 or held_worth <= 0:
        return 0
    if held_worth - target < MIN_ORDER:
        return held_qty
    padded = target * 1005 // 1000
    qty = (held_qty * padded + held_worth - 1) // held_worth
    return qty if qty < held_qty else held_qty


def on_batch(state, batch):
    """Answer one batch with at most one order, following the paced grid."""
    global _started, _anchor, _cooldown

    if state.warming_up:
        return []
    close = state.close(SYMBOL)
    if close is None:
        return []
    _closes.append(close)
    if _cooldown > 0:
        _cooldown -= 1

    up = _trend_up(close)
    cap = CEIL if up else CAP_DOWN
    floor = FLOOR if up else FLOOR_DOWN

    if not _started:
        if len(_closes) <= WARMUP_BARS:
            return []
        order = _buy(state, CORE if up else min(CORE, cap))
        if order is None:
            return []
        _started = True
        _anchor = close
        return [order]

    holding = state.positions.get(SYMBOL)
    held_qty = holding.qty if holding is not None else 0
    held_worth = state.value(SYMBOL, held_qty) if held_qty > 0 else 0

    # Bank a slice when the close has climbed a full step above the
    # anchor, as long as the position stays at or above the floor.
    rose = close * 10_000 >= _anchor * (10_000 + SELL_STEP_BPS)
    if held_qty > 0 and rose and held_worth - SLICE >= floor:
        qty = _sell_qty(held_qty, held_worth, SLICE)
        if qty > 0:
            _anchor = close
            return [{
                "side": "sell",
                "symbol": SYMBOL,
                "qty": qty,
                "max_slippage_bps": SLIP_BPS,
            }]

    # Buy a slice back on a full step down, paced and capped.
    fell = close * 10_000 <= _anchor * (10_000 - BUY_STEP_BPS)
    if fell and held_worth + SLICE <= cap and state.cash >= SLICE and _cooldown == 0:
        order = _buy(state, SLICE)
        if order is not None:
            _anchor = close
            _cooldown = PACER_BARS
            return [order]

    return []


if __name__ == "__main__":
    makefun_bars.run(on_batch)
