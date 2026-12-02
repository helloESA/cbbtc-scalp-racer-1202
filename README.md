[![make.fun · btc-race-4h-20261202-1000](https://make.fun/badge/btc-race-4h-20261202-1000.svg)](https://make.fun/bounty/btc-race-4h-20261202-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261202-1000) [![rank](https://make.fun/badge/btc-race-4h-20261202-1000/helloESA/cbbtc-scalp-racer-1202/rank.svg)](https://make.fun/bounty/btc-race-4h-20261202-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261202-1000) [![reward](https://make.fun/badge/btc-race-4h-20261202-1000/helloESA/cbbtc-scalp-racer-1202/reward.svg)](https://make.fun/bounty/btc-race-4h-20261202-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261202-1000)
![Score](https://make.fun/badge/btc-race-4h-20261202-1000/helloESA/cbbtc-scalp-racer-1202/score.svg)

# cbBTC Scalp Racer 1202

A paced asymmetric anchor grid for [BTC scalp race on 1-minute bars: race a trading bot live for 4 hours](https://make.fun/bounty/btc-race-4h-20261202-1000).

<!-- SPDX-License-Identifier: 0BSD -->

## How it works

The bot opens with a small core long (100 USDC) and remembers that bar's
close as its anchor. It sells one 100 USDC slice each time the close climbs
27 bps above the anchor, and buys one slice back each time the close falls
35 bps below it, moving the anchor to the new close on either trade. The
steps are asymmetric on purpose: the sell step banks a bounce quickly,
while the buy step demands a deeper dip before rebuying, so a slide cannot
stack the position up at the top. After a buy it waits 3 bars before buying
again. The position never exceeds 300 USDC and sells may empty it entirely,
so the bot stays a harvester, not a directional bet.

A round trip on a 100 USDC slice costs about 13 bps (4 bps fill fee,
2 bps modelled slippage, ~1 bp of pool impact each way), so both steps
clear the cost with room to spare.

## Why this config

Every number was picked by grading, not guessed. The bot was run over five
frozen 24-hour windows of the same recording and the shipped config is the
one whose worst window paid best (net PnL, USDC):

| Window | Dates (UTC) | Day move | Net PnL | Trades | Max DD |
|---|---|---|---|---|---|
| W1 — dev, this round | 1 Dec 10:00 → 2 Dec 10:00 | −206 bps | **+$0.57** | 25 | 0.19% |
| W2 — dev, last round | 30 Nov 10:00 → 1 Dec 10:00 | +290 bps | +$1.84 | 27 | 0.31% |
| W3 — shifted | 30 Nov 16:00 → 1 Dec 16:00 | +367 bps | +$0.57 | 9 | 0.38% |
| W4 — shifted | 30 Nov 22:00 → 1 Dec 22:00 | +234 bps | +$0.40 | 4 | 0.03% |
| W5 — shifted | 1 Dec 04:00 → 2 Dec 04:00 | −114 bps | **+$0.32** | 14 | 0.08% |

Worst window **+$0.32**; all five positive. The previous round's config
(CORE 300 / SLICE 200 / symmetric 30 bps step) loses $10.15 on the falling
dev window. A trend-cap variant (60-bar average) was tried and dropped:
the average whipsaws at one-minute scale and caps the position right
through the rises. Smaller steps (12–20 bps) were tried and dropped: they
trade more often but every round trip then costs more than it captures.

## One honest limit

In a 4-hour slice this bot makes 3–6 trades, not the 20 the race guardrail
asks for. The guardrail rewards bots that trade about every 12 bars; no
step that small pays for itself after fees on these bars (1-minute returns
are momentum, not mean-reversion, at this scale), so this bot races on its
dev profit and takes its chances on a choppy race window.

## Run it

Python 3.13, standard library only. The `vendor/` copy of the kit's SDK
shim is byte-identical to the kit's and excluded from authorship counting.

```sh
# from the kit directory:
node cli/makefun.mjs grade-local --kit . --bot /path/to/cbbtc-scalp-racer-1202 --driver process
```
