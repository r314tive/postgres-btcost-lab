# Which connection got key 7?

Four readers made 240 calls each. I kept the number of calls on
key 7 at 240 and changed who made them. The other 720 were on key 8.

I measured the time to finish all 960 calls and divided by 960.
The unit is µs per completed call. The timer includes the signals
to start and finish, the choice of index and checking the replies.

| Calls on key 7 | Original plan | Two thresholds | Saved |
| --- | ---: | ---: | ---: |
| 60 per reader | 25.007 | 25.578 | -0.571 |
| 240 on one reader | 27.176 | 27.405 | -0.229 |

Both builds reuse batch memory. I subtracted the saving in the
first row from the saving in the second row.

The difference was +0.342 µs per call, or +1.37% of the first
reference time. The paired 95% interval was -0.84% to +3.76%.
The [test](protocol.md) left the order open.

The difference was positive on 7 of the 12 histories.
Across the three separate pairs of orders the estimates ranged
from -0.262 to +0.769 µs.

## Time to finish the batch

The centre columns keep the same total share of key 7. The outer
columns give all the calls to one key.

| Build | Only 8 | Even | One | Only 7 |
| --- | ---: | ---: | ---: | ---: |
| native | 24.500 | 25.297 | 27.660 | 29.484 |
| kpool | 24.358 | 25.007 | 27.176 | 29.502 |
| kfixed | 24.944 | 25.578 | 27.405 | 29.058 |
| kplus | 24.948 | 25.532 | 27.357 | 29.369 |
| klinear | 25.082 | 25.667 | 27.347 | 29.299 |

Native is unmodified PostgreSQL. The other four builds use batch
reuse. kpool keeps the original plan. kfixed uses two thresholds,
kplus uses the confidence table and klinear estimates time saved.

| Secondary comparison | Difference, µs | Difference | Interval |
| --- | ---: | ---: | ---: |
| kfixed vs native | +0.536 | +2.12% | +0.22% to +4.57% |
| kplus vs kpool | +0.344 | +1.38% | -0.42% to +4.24% |
| klinear vs kpool | +0.489 | +1.95% | -0.49% to +4.40% |
| kplus vs kfixed | +0.002 | +0.01% | -2.40% to +3.33% |
| klinear vs kfixed | +0.146 | +0.57% | -2.24% to +3.39% |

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
| even | kpool | +1.15% | small (-4.42%) | 0.000 | +29.0 |
| even | kfixed | -1.11% | broad (-6.91%) | 0.000 | -28.1 |
| even | kplus | -0.93% | broad (-5.95%) | 357.118 | -380.6 |
| even | klinear | -1.46% | cheap (-9.90%) | 357.164 | -394.1 |
| one | kpool | +1.75% | small (-3.32%) | 0.000 | +48.4 |
| one | kfixed | +0.92% | many (-9.26%) | 0.000 | +25.6 |
| one | kplus | +1.10% | many (-7.09%) | 357.118 | -326.8 |
| one | klinear | +1.13% | small (-9.04%) | 357.164 | -325.9 |

## Did the readers run together?

For each block I recorded the time between the first and last
reader starting, and the time when all four were inside their
loops. The overlap divides the latter by the whole block.
The last column counts blocks with no common interval. I kept
those in the measurements too.

| Traffic | Build | Start spread, µs | Overlap | No overlap |
| --- | --- | ---: | ---: | ---: |
| even | kpool | 45.0 | 80.72% | 0 / 288 |
| even | kfixed | 43.8 | 79.89% | 0 / 288 |
| one | kpool | 45.5 | 69.15% | 0 / 288 |
| one | kfixed | 43.2 | 73.66% | 0 / 288 |

Those are medians across the B blocks. A and B run the same plan on
native and kpool. Here are the within-cluster A minus B differences
in µs per completed call, aggregated by history.

| Build | Only 8 | Even | One | Only 7 |
| --- | ---: | ---: | ---: | ---: |
| native | -0.188 | +0.341 | -0.028 | -0.309 |
| kpool | -0.101 | +0.533 | +0.121 | -0.435 |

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
