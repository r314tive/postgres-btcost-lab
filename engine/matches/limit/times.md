# The two times at the first refusal

I used 125 matches after 473 updates and 122 after 715. At each
count I ran the same inserts twice. Out omits `ver` from ANALYZE.
In includes it.

Times below are µs per completed call except for the cost of one
ANALYZE. I averaged six schedules and rounded after subtracting.

## On four connections

On Packed, one reader looked up code 7 each time. The others looked
up code 8. Stock is unmodified PostgreSQL. Pool only changes the
batch allocator. On the build with both thresholds, Original and
Live use the same connection. I divided the time to the last reply
by 960. Live pays for the decision on each call.

| Updates | Idle | ver | Stock | Original | Live | Saved vs stock | vs pool | vs original |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 473 | Default | Out | 30.563 | 30.291 | 32.681 | −2.118 | −1.576 | −2.390 |
| 473 | Default | In | 30.680 | 30.647 | 31.053 | −0.372 | −0.253 | −0.406 |
| 473 | Poll | Out | 8.383 | 8.278 | 8.947 | −0.564 | −0.875 | −0.669 |
| 473 | Poll | In | 8.537 | 8.387 | 8.411 | +0.126 | −0.253 | −0.024 |
| 715 | Default | Out | 31.833 | 31.972 | 32.585 | −0.752 | −0.313 | −0.613 |
| 715 | Default | In | 31.738 | 31.776 | 32.076 | −0.338 | −0.070 | −0.300 |
| 715 | Poll | Out | 9.721 | 9.792 | 8.635 | +1.086 | +1.255 | +1.157 |
| 715 | Poll | In | 10.354 | 9.818 | 10.098 | +0.256 | −0.187 | −0.280 |

## One ANALYZE per 100,000 calls

I timed ANALYZE between two server timestamps. This includes two
local round trips. I took the mean over the four builds and both
cluster orders for each table on each schedule. I added that cost
once per 100,000 calls to each live time.

| Updates | Idle | Out, ms | In, ms | Extra per call, µs | Saved before charge, µs | After, µs |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 473 | Default | 11.337 | 11.887 | +0.006 | +1.628 | +1.623 |
| 473 | Poll | 11.759 | 12.795 | +0.010 | +0.536 | +0.526 |
| 715 | Default | 10.717 | 11.866 | +0.011 | +0.509 | +0.498 |
| 715 | Poll | 11.619 | 13.271 | +0.017 | −1.462 | −1.479 |

The last two columns subtract In from Out. If I use an original
statement as the baseline on each copy, the change in saving also
includes the difference between the two original times. Those
baselines can move.

[Change the number of calls offline](refresh.html) · [Run locally](linux.md)

## Repeat a recorded choice

On a [separate build](../../price/protocol.md) I replayed the index
selected for each key. Gross is what I saved with the answer in
hand. Choice is the extra time to find the answer. Gross minus
Choice gives Net. The cost in this table is already in Live above.
The ANALYZE charge is separate.

| Updates | Idle | ver | Gross | Choice | Net | Control | B − D |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 473 | Default | Out | −1.329 | +0.931 | −2.260 | +0.053 | +0.046 |
| 473 | Default | In | −0.211 | +0.003 | −0.214 | +0.122 | −0.109 |
| 473 | Poll | Out | +0.224 | +0.956 | −0.732 | +0.126 | +0.061 |
| 473 | Poll | In | −0.202 | −0.150 | −0.052 | −0.065 | +0.069 |
| 715 | Default | Out | +0.338 | +1.062 | −0.724 | −0.145 | +0.020 |
| 715 | Default | In | −0.122 | +0.271 | −0.392 | +0.005 | −0.084 |
| 715 | Poll | Out | +2.202 | +1.132 | +1.071 | −0.110 | +0.476 |
| 715 | Poll | In | −0.257 | −0.136 | −0.121 | −0.024 | +0.135 |

Control uses the same subtraction with a third live statement in
place of the replay. B and D both choose the index. I measured both
checks on the two-threshold build without replay. A negative
Choice means the live statement ran faster in this sample. Even
B and D differed by 0.476 µs at 122 on Poll without `ver`.

## Where did the calls on code 7 go?

I subtracted the saving on Out from the saving on In against the
original statement on the same connection. Positive means I saved
more with `ver` included. This table uses warm calls alone.

| Updates | Idle | Packed | Even | Only 7 | Only 8 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 473 | Default | +1.984 | +0.646 | +2.169 | +0.406 |
| 473 | Poll | +0.645 | +0.088 | +0.290 | +0.003 |
| 715 | Default | +0.313 | +0.009 | +0.237 | −0.074 |
| 715 | Poll | −1.437 | −0.389 | −2.260 | +0.031 |

On Even, each reader got 60 of the 240 calls on code 7. On the last
two mixes all 960 calls in a block used one key. On code 8 the second
index stayed closed.

[All counts and intervals](tables/estimates.csv) · [Each schedule](tables/prices.csv) · [Back to the cutoffs](README.md)
