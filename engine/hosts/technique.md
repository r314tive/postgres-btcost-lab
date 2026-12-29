# Why did I get different savings?

I ran the same twelve update histories in a shuffled order and in
reverse. I kept the batch allocator fixed. In each order I measured
the saving from the thresholds on Packed minus the saving on Even.

I took the absolute difference between the two answers. A large value
means I got poor agreement when I repeated the test. The answer can
move even when both builds use the original path.

In [pair 1](scatter-plan.md) I saw 1.907 µs per completed call with
the default and 2.045 with polling at four readers on six CPUs.
I wrote down two checks and used **pairs 2 to 6** for them.
[The main comparison](README.md) includes all six.

## The last finish

I split the time in each block into the average reader loop, the
gap between the average and the last finish, and the time at release
and collection. I kept the sign of each term relative to the total
difference. Negative values offset other terms.

| Default, µs | Loops | Gap | Release and collection | Total |
| --- | ---: | ---: | ---: | ---: |
| 3 on 6 CPUs | 0.319 | 0.170 | −0.003 | 0.486 |
| 4 on 6 CPUs | 1.680 | 0.670 | +0.006 | 2.356 |
| 4 on 6, original path | 2.034 | −0.090 | +0.005 | 1.949 |
| 4 on 4, each with its backend | 0.107 | 0.410 | 0.000 | 0.517 |

| Poll, µs | Loops | Gap | Release and collection | Total |
| --- | ---: | ---: | ---: | ---: |
| 3 on 6 CPUs | 0.757 | 2.047 | +0.001 | 2.805 |
| 4 on 6 CPUs | 0.617 | 1.887 | +0.001 | 2.506 |
| 4 on 6, original path | 0.748 | 1.815 | 0.000 | 2.562 |
| 4 on 4, each with its backend | 0.331 | 2.051 | +0.001 | 2.383 |

The gap contributed more with polling in four of the five pairs at
four readers on six CPUs. The exception was pair 2. With the original
plan on both builds it contributed more in all five pairs.

I can also split the same total by mix. With polling, Packed contributed
+2.510 µs and Even −0.004. The loop of the reader doing all 240
lookups on key 7 contributed +2.567. Other readers finishing later
offset 0.059. With the default, I got +1.215 on Packed and +1.141
from subtracting Even.

These are two ways to account for elapsed time. They don't say why
a particular loop slowed down. The imbalance also appeared with
the clients and backends pinned. Migration during a block isn't
necessary for this result.

[Default](tables/default/components.csv) · [Poll](tables/poll/components.csv) ·
[How to add the terms](scatter-plan.md#which-part-moved)

## Take the baseline from the same cluster

In the separate [rotation runs](../rotation/protocol.md), both the
original statement and the live choice ran on the same connection.
I exchanged the two original statement times between orders, keeping
the choices in place. The number of observations and the mean saving
stay exactly the same.

| Disagreement, µs per call | Same cluster | Exchanged | Pairs favouring the same cluster |
| --- | ---: | ---: | ---: |
| Default | 0.483 | 0.767 | 4 / 5 |
| Poll | 0.808 | 1.236 | 5 / 5 |
| Default, identical statements | 0.491 | 0.935 | 5 / 5 |
| Poll, identical statements | 0.742 | 1.074 | 4 / 5 |

On pair 1, which suggested this check, I got 0.564 against 0.747
at the default and 0.679 against 0.771 with polling.

I would keep a reference statement on the same connections when
measuring a change like this. It shares some of the variation
between clusters. The [comparison against unmodified PostgreSQL](costs.md)
still needs separate builds.

[Default](tables/default/exchange.csv) · [Poll](tables/poll/exchange.csv) ·
[Calculation](scatter.py) · [Plan](scatter-plan.md#use-each-observation-twice)
