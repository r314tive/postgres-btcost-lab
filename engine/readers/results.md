# Which connection got key 7?

Four readers made 240 calls each. I kept the number of calls on
key 7 at 240 and changed who made them. The other 720 were on key 8.

I measured the time to finish all 960 calls and divided by 960.
The unit is µs per completed call. The timer includes the signals
to start and finish, the choice of index and checking the replies.

| Calls on key 7 | Original plan | Two thresholds | Saved |
| --- | ---: | ---: | ---: |
| 60 per reader | 23.949 | 24.052 | -0.103 |
| 240 on one reader | 25.892 | 25.075 | +0.816 |

Both builds reuse batch memory. I subtracted the saving in the
first row from the saving in the second row.

The difference was +0.920 µs per call, or +3.84% of the first
reference time. The paired 95% interval was +1.04% to +6.76%.
The [test](protocol.md) favoured a larger saving with one reader handling key 7.

The difference was positive on 8 of the 12 histories.
Across the three separate pairs of orders the estimates ranged
from +0.721 to +0.920 µs.

## Time to finish the batch

The centre columns keep the same total share of key 7. The outer
columns give all the calls to one key.

| Build | Only 8 | Even | One | Only 7 |
| --- | ---: | ---: | ---: | ---: |
| native | 23.234 | 24.256 | 25.717 | 28.054 |
| kpool | 22.913 | 23.949 | 25.892 | 27.942 |
| kfixed | 23.002 | 24.052 | 25.075 | 27.392 |
| kplus | 23.578 | 24.491 | 25.882 | 27.902 |
| klinear | 23.211 | 23.874 | 25.524 | 27.633 |

Native is unmodified PostgreSQL. The other four builds use batch
reuse. kpool keeps the original plan. kfixed uses two thresholds,
kplus uses the confidence table and klinear estimates time saved.

| Secondary comparison | Difference, µs | Difference | Interval |
| --- | ---: | ---: | ---: |
| kfixed vs native | +0.438 | +1.81% | -0.54% to +4.52% |
| kplus vs kpool | +0.552 | +2.30% | +0.64% to +5.09% |
| klinear vs kpool | +0.293 | +1.22% | -1.19% to +4.27% |
| kplus vs kfixed | -0.368 | -1.53% | -3.24% to +1.16% |
| klinear vs kfixed | -0.627 | -2.61% | -4.61% to -0.12% |

A positive difference means that concentrating calls on key 7
improved the test build's saving over its reference. Either build
can still finish sooner when the calls are evenly distributed.

## Would it cover training?

I charged for the earlier Workbench training interval and fit once.
These projections assume the measured rates over 100 million calls
in batches like these. I excluded development, compilation and refits.
Each saving compares with unmodified PostgreSQL.

| Traffic | Build | Saving | Worst history | Setup, s | Net saved, s |
| --- | --- | ---: | --- | ---: | ---: |
| even | kpool | +1.27% | drift (-3.21%) | 0.000 | +30.7 |
| even | kfixed | +0.84% | other (-6.03%) | 0.000 | +20.4 |
| even | kplus | -0.97% | drift (-6.59%) | 357.118 | -380.6 |
| even | klinear | +1.58% | many (-6.15%) | 357.164 | -319.0 |
| one | kpool | -0.68% | drift (-4.28%) | 0.000 | -17.4 |
| one | kfixed | +2.50% | other (-5.36%) | 0.000 | +64.2 |
| one | kplus | -0.64% | drift (-7.38%) | 357.118 | -373.6 |
| one | klinear | +0.75% | hidden (-6.47%) | 357.164 | -337.8 |

## Did the readers run together?

For each block I recorded the time between the first and last
reader starting, and the time when all four were inside their
loops. The overlap divides the latter by the whole block.
The last column counts blocks with no common interval. I kept
those in the measurements too.

| Traffic | Build | Start spread, µs | Overlap | No overlap |
| --- | --- | ---: | ---: | ---: |
| even | kpool | 42.4 | 79.83% | 0 / 288 |
| even | kfixed | 42.9 | 81.60% | 0 / 288 |
| one | kpool | 42.5 | 71.68% | 0 / 288 |
| one | kfixed | 43.8 | 74.98% | 0 / 288 |

Those are medians across the B blocks. A and B run the same plan on
native and kpool. Here are the within-cluster A minus B differences
in µs per completed call, aggregated by history.

| Build | Only 8 | Even | One | Only 7 |
| --- | ---: | ---: | ---: | ---: |
| native | -0.047 | +0.277 | +0.128 | -0.646 |
| kpool | +0.268 | +0.592 | +0.023 | -0.495 |

## Scope

360 fresh clusters, 11,520 timed blocks and 11,059,200 calls.
Ten more clusters repeated two earlier examples as checks.
All readers used local sockets and warmed generic plans. One
writer held its changes open. The next block waited for the
slowest reader. Connection setup and preparation were outside
the timer. The result describes this batch and this VM.

I resampled three pairs of orders within each history 2,500 times.
These twelve histories stay fixed. Only the comparison of kfixed
with kpool was primary.

[Histories](tables/cases.csv) · [Blocks](tables/blocks.csv) · [Comparisons](tables/comparisons.csv) · [Records](runs.tar.gz)
