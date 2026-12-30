# The same rows in two orders

I changed the [order of inserts](plan.md) before building the two
indexes. Each block on Packed had 240 calls on code 7 from one reader
and 720 on code 8 from the other three. I timed to the last reply
and divided by 960. These are µs per completed call over six schedules.

## How long did it take?

Stock is unmodified PostgreSQL. Pool only changes the batch
allocator. Live uses both thresholds and pays for the choice.
Original uses the original statement on the same connection.

| Updates | Idle | Matches | Layout | Stock | Original | Live | Saved vs stock | vs pool | vs original |
| ---: | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 473 | Default | 64 | Spread | 30.068 | 30.153 | 31.216 | −1.148 | −0.928 | −1.062 |
| 473 | Default | 64 | Close | 30.653 | 30.836 | 30.799 | −0.146 | −0.246 | +0.038 |
| 473 | Default | 112 | Spread | 30.378 | 30.740 | 32.799 | −2.420 | −2.165 | −2.058 |
| 473 | Default | 112 | Close | 30.545 | 30.772 | 31.454 | −0.909 | −1.021 | −0.682 |
| 473 | Poll | 64 | Spread | 8.547 | 8.618 | 7.943 | +0.604 | +0.617 | +0.675 |
| 473 | Poll | 64 | Close | 8.504 | 8.536 | 7.127 | +1.377 | +1.385 | +1.409 |
| 473 | Poll | 112 | Spread | 8.570 | 8.453 | 9.112 | −0.542 | −0.774 | −0.659 |
| 473 | Poll | 112 | Close | 8.435 | 8.328 | 8.262 | +0.173 | +0.341 | +0.066 |
| 715 | Default | 64 | Spread | 32.120 | 32.086 | 31.502 | +0.618 | +0.714 | +0.583 |
| 715 | Default | 64 | Close | 32.510 | 32.367 | 30.473 | +2.037 | +1.473 | +1.894 |
| 715 | Default | 112 | Spread | 31.429 | 31.377 | 31.710 | −0.282 | −0.133 | −0.333 |
| 715 | Default | 112 | Close | 31.914 | 32.098 | 31.309 | +0.605 | +1.149 | +0.789 |
| 715 | Poll | 64 | Spread | 10.147 | 10.414 | 7.700 | +2.448 | +2.413 | +2.714 |
| 715 | Poll | 64 | Close | 10.470 | 10.469 | 6.954 | +3.516 | +3.125 | +3.515 |
| 715 | Poll | 112 | Spread | 10.053 | 10.155 | 8.711 | +1.341 | +1.374 | +1.444 |
| 715 | Poll | 112 | Close | 10.123 | 10.604 | 8.182 | +1.941 | +1.941 | +2.422 |

## How much did each time change?

Here I subtract the live time on Close from the live time on Spread.
The last two columns give the increase in saving on Close against
each baseline. The baselines move too.

| Updates | Idle | Matches | Live on Spread | Live on Close | Saved | Change vs stock | Change vs pool |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 473 | Default | 64 | 31.216 | 30.799 | +0.417 | +1.002 | +0.682 |
| 473 | Default | 112 | 32.799 | 31.454 | +1.345 | +1.512 | +1.145 |
| 473 | Poll | 64 | 7.943 | 7.127 | +0.816 | +0.772 | +0.767 |
| 473 | Poll | 112 | 9.112 | 8.262 | +0.850 | +0.715 | +1.115 |
| 715 | Default | 64 | 31.502 | 30.473 | +1.029 | +1.419 | +0.759 |
| 715 | Default | 112 | 31.710 | 31.309 | +0.401 | +0.887 | +1.281 |
| 715 | Poll | 64 | 7.700 | 6.954 | +0.745 | +1.068 | +0.712 |
| 715 | Poll | 112 | 8.711 | 8.182 | +0.529 | +0.599 | +0.567 |

## What did the choice cost?

I [recorded the choice](../../price/protocol.md) on another build.
Gross is the saving with that answer in hand. Choice is the extra
time to make the decision. Gross minus Choice gives Net, before
rounding. The live times above already include the decision.

| Updates | Idle | Matches | Layout | Gross | Choice | Net | Control | B − D |
| ---: | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 473 | Default | 64 | Spread | +0.469 | +1.468 | −0.999 | −0.159 | −0.006 |
| 473 | Default | 64 | Close | +1.383 | +1.375 | +0.009 | −0.060 | +0.263 |
| 473 | Default | 112 | Spread | −0.580 | +1.491 | −2.071 | +0.098 | +0.111 |
| 473 | Default | 112 | Close | +0.380 | +1.335 | −0.956 | −0.022 | +0.073 |
| 473 | Poll | 64 | Spread | +1.854 | +1.200 | +0.654 | −0.100 | +0.051 |
| 473 | Poll | 64 | Close | +2.673 | +1.249 | +1.424 | −0.148 | −0.039 |
| 473 | Poll | 112 | Spread | +0.501 | +1.177 | −0.676 | +0.081 | −0.232 |
| 473 | Poll | 112 | Close | +1.411 | +1.338 | +0.072 | +0.117 | +0.394 |
| 715 | Default | 64 | Spread | +1.609 | +1.222 | +0.387 | +0.018 | −0.071 |
| 715 | Default | 64 | Close | +2.885 | +1.032 | +1.853 | +0.149 | +0.182 |
| 715 | Default | 112 | Spread | +0.888 | +1.320 | −0.432 | −0.172 | −0.197 |
| 715 | Default | 112 | Close | +2.207 | +1.338 | +0.869 | +0.151 | +0.282 |
| 715 | Poll | 64 | Spread | +3.114 | +0.744 | +2.370 | +0.126 | −0.069 |
| 715 | Poll | 64 | Close | +4.262 | +0.855 | +3.407 | −0.059 | −0.043 |
| 715 | Poll | 112 | Spread | +2.250 | +0.894 | +1.356 | +0.050 | +0.447 |
| 715 | Poll | 112 | Close | +3.154 | +0.861 | +2.293 | −0.039 | +0.440 |

Control repeats the subtraction for Choice on the two-threshold
build, with another live choice in place of replay. B and D are two
live statements on that build.

Moving the matches changed the saving with a recorded choice by
+0.819 to +1.319 µs. The change in the price of choosing ranged
from −0.190 to +0.161 µs. I used the same route on both layouts.

## Keep the layout and change the count

I took the saving against Original at 64 matches and subtracted
the saving at 112. Positive means I lost some of the saving at
the higher count. Page counts were the same at both ends.

| Updates | Idle | Order | Loss in saving | 95% interval | Positive |
| ---: | --- | --- | ---: | --- | ---: |
| 473 | Default | Spread | +0.996 | +0.679 to +1.265 | 6/6 |
| 473 | Default | Close | +0.719 | +0.263 to +1.188 | 5/6 |
| 473 | Poll | Spread | +1.334 | +0.901 to +1.799 | 6/6 |
| 473 | Poll | Close | +1.342 | +0.907 to +1.841 | 6/6 |
| 715 | Default | Spread | +0.917 | +0.600 to +1.233 | 6/6 |
| 715 | Default | Close | +1.105 | +0.834 to +1.386 | 6/6 |
| 715 | Poll | Spread | +1.270 | +0.891 to +1.674 | 6/6 |
| 715 | Poll | Close | +1.093 | +0.708 to +1.479 | 6/6 |

## Other mixes

These are the changes in saving against the original statement
on the same connection. Positive means I saved more on Close.

| Updates | Idle | Matches | Packed | Even | Only 7 | Only 8 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 473 | Default | 64 | +1.100 | +0.288 | +1.234 | +0.195 |
| 473 | Default | 112 | +1.377 | +0.402 | +1.151 | −0.087 |
| 473 | Poll | 64 | +0.734 | +0.096 | +0.725 | −0.070 |
| 473 | Poll | 112 | +0.725 | +0.212 | +0.875 | +0.049 |
| 715 | Default | 64 | +1.311 | +0.219 | +1.096 | +0.242 |
| 715 | Default | 112 | +1.122 | +0.278 | +1.169 | −0.221 |
| 715 | Poll | 64 | +0.801 | +0.222 | +0.974 | +0.096 |
| 715 | Poll | 112 | +0.978 | +0.241 | +0.815 | +0.055 |

Even divides the 240 calls on code 7 equally. On the two single-key
mixes every reader looks up the same key. On code 8 the second index
stayed closed.

[Estimates and intervals](tables/estimates.csv) · [Each schedule](tables/prices.csv) · [Back to the layouts](README.md)
