# What did the earlier scan do?

In both tests, the old transaction ended before query preparation.
It ended before the earlier index scan in one test and just after it
in the other.

The `seen` patch chose the same index with the same estimated cost,
8.37. The lookup took 3 buffer accesses in one case and 22 in the other.

[Plans](evidence/horizon.jsonl.gz) · [Prediction](horizon-prediction.md) · [Exact fractions](history.json) · [Calculation](history.py)

## Two runs of t002844

A prepared transaction held back cleanup during the updates and
`ANALYZE`. The same session first scanned the unique code index U for key 7
using a plain index scan, then used a generic plan for keys 7 and 8. The
`project` patch chose the version index V at a cost of 12.58 for key 7.

Each cell counts hits and reads at the plan root. The last two columns
give project / seen. The totals include the previous scan.

| Release | Previous U | Key 7, project | Key 7, seen | Key 8 | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before U | 22 | 8 | 3 | 5 / 3 | 35 / 28 |
| After U | 21 | 8 | 22 | 6 / 3 | 35 / 46 |

The chosen plan and cost failed to distinguish the histories. Other
observations could still differ, including the cost of the earlier
scan itself. This run did not record individual page flags.

## How much is it worth distinguishing the cases?

Let p be the fraction of early releases. Keep the observed costs fixed
and consider key 7 alone. The expected cost of project is 8. The cost
of seen is `3p + 22(1 − p) = 22 − 19p`. They tie at p = 14/19.

With the case known in advance, the cost would be `3p + 8(1 − p) = 8 − 5p`.
The maximum saving over the better fixed rule is
`min(5p, 14(1 − p))`. At an even split that leaves 2.5 accesses to pay
for the information.

For the full sequence the difference is `11 − 18p`. The tie moves to
11/18 and perfect information is worth 3.5 accesses at an even split.
Both sequences already paid for the first scan. Adding a scan just for
its signal would cost another 21 or 22.

Without a prior, the worst regret is 5 for project and 14 for seen.
Choosing seen with probability q gives worst expected regret
`max(5(1 − q), 14q)`. The minimum is 70/19 at q = 5/19. This finite
comparison leaves planning cost and plan stability open.

## How many repeats?

The first and warmed costs formed the basis for a [prediction](series-prediction.md) of
what would happen on 16 consecutive calls for key 7 without an
intervening read of key 8.

| Cases | Cumulative bridge − project | Tie | First win | At 16 |
| --- | --- | ---: | ---: | ---: |
| t002808 and t002844 | 14 − 2(n − 1) | 8 | 9 | −16 |
| t002827 | 1 − (n − 1) | 2 | 3 | −14 |

All 96 prefixes agreed across the three cases and two reversed runs.
The prefixes overlap. The initial losses still fail the original rule.

## A preceding lookup

On 12 fresh configurations and four maintenance and horizon settings,
seen won 9, tied 78 and lost 9 comparisons after a lookup of key 7.
Including that lookup raised the sum from 1,605 to 1,629. After a
lookup of the other key all 96 comparisons tied.

The next test [crossed](cross-prediction.md) `INCLUDE (pad)` with the plan
mode on h04, h06 and h11. Both orders agreed. With INCLUDE, seen's
costs on key 7 rose from 3 to 7, 3 to 16 and 5 to 31 respectively.
The earlier U on h11 went from 47 to 99. Project stayed at 8 on key 7.

On key 8 the generic plan kept U at 3. A custom plan chose V at 8.
Project also used V, but after a previous V it needed 5. Even the same
second path can do different work. Case selection followed the
first comparison.

Five [short SQL examples](witnesses/) ran again in psql. The
[ten plans](rechecked.jsonl.gz) agreed on path and B. These are separate
from the 846 Workbench runs with 5,600 plans. A follow-up test
[recorded the leaf visits and dead items](signal/README.md).
