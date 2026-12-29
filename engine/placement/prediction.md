# What could I tell before release?

I used [run 1](before.md) to choose the calculation. Here are runs
2 to 6. The four readers could move within the same set of CPUs.

First I looked at blocks where some clients shared a CPU with their
own backend and some didn't, just before release. I used unmodified
PostgreSQL and the even mix. The percentages refer to the clients
on a different CPU from their backend.

| Shared CPUs | Mixed blocks | Share of readers | Share of last finishes |
| ---: | ---: | ---: | ---: |
| 6 | 405 of 960 | 67.9% | 87.7% |
| 4 | 784 of 960 | 54.5% | 68.1% |

Those readers finished last more often than their share in each
of the five runs. [Counts by run](tables/before.csv)

## Time saved by the two thresholds

I fitted the time for a block to the number of clients sharing
a CPU with their backend. I used the resulting line to estimate
how much the [change in saving](README.md#who-gets-key-7) differed
between opposite orders of the same experiment.

The rows show mean absolute error over twelve histories and five
runs, in µs per completed call.

| Shared CPUs | From starting positions | Predict no difference |
| ---: | ---: | ---: |
| 6 | 2.72 | 2.58 |
| 4 | 6.84 | 8.04 |

The estimate helped on four shared CPUs. On the original six it
did a little worse than zero. In either case I still had to observe
the start of every block. The two processes can move after that.

The 768 blocks used to fit the two lines took 17.32 s plus 0.18 s
to read the counters, excluding setup. I used those measurements
only for the analysis. The index rule doesn't read CPU numbers.

[Calculation](at_release.py) · [Errors by history](tables/residuals.csv) · [Locations](tables/locations.csv) · [Unmodified PostgreSQL in block order](tables/sequence.csv)
