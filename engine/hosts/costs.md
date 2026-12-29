# What I paid

I used four readers on six shared CPUs. Each connection had a warm
prepared statement. The two indexes were already present. I measured
the time to finish a block and divided by 960.

## Live calls

The [two thresholds](../rules/README.md) start on the unique index
on `(code)`. They can look at `(tenant, ver)` and go back to the first
scan. This build also reuses memory for the first batch. I timed a
second copy of PostgreSQL with just that allocator change.

| µs per completed call | Default Even | Default Packed | Poll Even | Poll Packed |
| --- | ---: | ---: | ---: | ---: |
| Unmodified PostgreSQL | 28.082 | 30.929 | 6.095 | 11.258 |
| With batch reuse | 28.073 | 31.163 | 5.932 | 10.991 |
| Reuse and two thresholds | 28.134 | 30.511 | 5.700 | 9.226 |
| Saved against unmodified | −0.051 | +0.418 | +0.394 | +2.033 |
| Saved with reuse on both sides | −0.061 | +0.652 | +0.232 | +1.765 |

These are separate clusters for each build. Differences use the
unrounded times. [Default](tables/default/estimates.csv) ·
[Poll](tables/poll/estimates.csv) · [Earlier test with new connections](../scaling/results.md#new-connections)

## When the larger saving took longer

I looked at Packed again with each client and backend sharing a CPU.

| µs per completed call | Default | Poll |
| --- | ---: | ---: |
| Unmodified PostgreSQL | 8.236 | 12.543 |
| Reuse and two thresholds | 6.899 | 10.775 |
| Saved against unmodified | +1.337 | +1.768 |

The saving grew in all six pairs of boots. In all six the live
calls also took longer. The original plan slowed down more.
These are the [Together rows](tables/pairs.csv), with the CPU
assignments in place before the clock started.

## If I knew the path

I went back to six shared CPUs for the
[four rotations](../rotation/protocol.md). On a diagnostic build I
recorded one path for each key. I compared choosing the path at
every call with looking it up on the same connection.
The lookup still uses the wrapper and opens the first scan.
I kept all the work done on the live calls.

| µs per completed call | Default Even | Default Packed | Poll Even | Poll Packed |
| --- | ---: | ---: | ---: | ---: |
| Saved with the answer recorded | +0.291 | +1.405 | +0.496 | +2.612 |
| Extra time to choose | +0.229 | +0.765 | +0.150 | +0.666 |
| Saved after choosing | +0.062 | +0.640 | +0.346 | +1.946 |
| Same choice in both arms | −0.010 | +0.047 | +0.016 | −0.005 |
| Saved on one connection without the diagnostic | +0.039 | +0.624 | +0.330 | +1.931 |
| Saved against unmodified, separate clusters | +0.107 | +0.598 | +0.377 | +1.963 |

The first row minus the second gives the third. The live results
already include the second row. On Packed, the cost over replay
fell by 0.098 µs (95% interval 0.022 to 0.171). After subtracting
the identical-choice control I get 0.047 (−0.104 to +0.194).
Most of the difference in the diagnostic saving was in the first
row. I wouldn't infer a faster decision from the larger saving.

The two methods disagree on the sign against unmodified PostgreSQL
on Even at the default setting. The placement run measured −0.051 µs.
With rotations I got +0.107 (+0.072 to +0.158). I keep the two tests
separate. They differ in sequence, connections and number of blocks.

I also split the saving on the same connection without the diagnostic.
On Packed it grew by 1.307 µs with polling. Of that, 0.932 µs came
from the [gap between the average and the last finish](technique.md#the-last-finish).
The rest, 0.375 µs, includes the average reader loop, release and
collection. I used the `within` rows for `elapsed` and `gap` in
[pairs.csv](tables/pairs.csv). This accounts for a difference in
mean savings. The [variation between orders](technique.md) is a
separate question.

For key 7 the rule chose the other index in seven of twelve histories.
In `drift` and `hidden` it sometimes opened that index and returned
to the first scan. I counted 34,560 such calls per setting across
all four mixes on the diagnostic build. The counts agreed between
[default](tables/default/decisions.csv) and [poll](tables/poll/decisions.csv).

## At 100 million calls

I used the placement times against unmodified PostgreSQL. I charged
the [earlier fit and its input run](../confidence/tables/training-cost.json)
once to the confidence table. It cost 357.12 s. I used the same
charge in both columns for the host settings. I didn't rerun training.
There is no fitting charge for the thresholds. I picked them after
looking at earlier examples.

| Seconds saved | Default Even | Default Packed | Poll Even | Poll Packed |
| --- | ---: | ---: | ---: | ---: |
| Two thresholds | −5.13 | +41.84 | +39.44 | +203.25 |
| Table before training | −8.74 | +10.75 | +21.07 | +112.24 |
| Table after training | −365.86 | −346.37 | −336.05 | −244.87 |

This extrapolation assumes the same rate and mix for the whole run.
It excludes creating or maintaining an additional index.
[Default](tables/default/training.csv) · [Poll](tables/poll/training.csv)

## Host time

I added the two driver times in each boot. This includes cluster
setup, warm-up, checks inside the drivers and shutdown. It excludes
boot, pgbench and the audit between runs.

| Mean per boot, seconds | Default | Poll |
| --- | ---: | ---: |
| Placement, elapsed | 508.8 | 293.4 |
| Rotations, elapsed | 851.9 | 309.2 |
| Both, elapsed | 1,360.7 | 602.6 |
| Placement, QEMU CPU time | 928.8 | 1,764.1 |
| Rotations, QEMU CPU time | 2,586.4 | 1,859.9 |
| Both, QEMU CPU time | 3,515.2 | 3,624.0 |

Polling saved 758.1 s of elapsed time over both runs. The difference
in QEMU CPU time went in opposite directions in the two tests.
Together they took 108.8 more CPU seconds with polling. The interval
runs from 46.8 fewer to 250.0 more. Even without clients I measured
5.99 busy CPUs in QEMU with polling. I used it as an experiment.

[How I read the counters](reading.md#what-windows-saw) ·
[Paired comparisons](tables/pairs.csv) · [Summary](README.md)
