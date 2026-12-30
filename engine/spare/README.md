# Which CPUs have to stay busy?

I exchanged two of four PostgreSQL backends. One of those two
readers was last to finish in each of **768** blocks on unmodified
PostgreSQL with the even mix and statement B. I could change how
long they took by moving two low-priority loops. I left the clients
and backends alone.

I used the [same guest](../hosts/lab.md) with its default idle
setting. I numbered four CPUs A to D. The two other CPUs were
spare. The loops ran on the spare pair, AB, CD or nowhere (Off).

![Moving both loops changed the time for one client on separate CPUs and for four clients with two backends exchanged.](positions.svg)

[Plan](protocol.md) · [Block means](tables/boots.csv) · [CPU time](tables/loops.csv)

## Four readers

In Together, each reader shared a CPU with its backend. In Half
I exchanged the backends on C and D. I divided the time to the last
reply by 960. The calls overlap.

| Loops | Together | Half | Added, µs per call |
| --- | ---: | ---: | ---: |
| Off | 6.319 | 19.068 | +12.750 |
| Spare | 6.505 | 19.321 | +12.816 |
| AB | 8.261 | 20.481 | +12.220 |
| CD | 8.007 | 11.554 | +3.547 |

Moving the loops from AB to CD cut the added time by **8.673 µs**.
The difference was positive on all eight boots. With all four
backends moved, the same comparison gave −0.385 µs.

I timed each reader's own loop too, dividing by its 240 calls.
In Half, moving the loops from AB to CD took the mean on C and D
from 80.38 to 44.56 µs. On A and B it went from 37.37 to 21.62 µs.
A reader on C or D still finished last every time. There were
24 ties between those two.

## One reader

I put the client on A. The server ran on A (One) or B (Apart).
With the loops on spare CPUs, Apart took 107.10 µs and One took
20.08. With the loops on AB, Apart took **23.89** and One took
**37.44**. Both sides moved.

| Difference in added time, µs | First four boots | Last four | Positive |
| --- | ---: | ---: | ---: |
| One reader, Spare minus AB | +99.59 | +101.52 | 8/8 |
| One reader, Spare minus CD | −0.22 | −0.27 | 3/8 |
| Four, two backends moved, AB minus CD | +8.87 | +8.48 | 8/8 |
| Four, all moved, AB minus CD | −0.84 | +0.07 | 3/8 |

[All eight boots](tables/gaps.csv) · [Try one end at a time](ends/plan.md)

## What I paid

Here are the savings from the [two thresholds](../rules/README.md)
in Half. Positive means the live choice finished sooner. I include
the decision, discarded work and any fallback. In Even each reader
gets 60 calls on key 7. In Packed one gets all 240.

| Loops | Even vs stock | Packed vs stock | Even vs same allocator | Packed vs same allocator |
| --- | ---: | ---: | ---: | ---: |
| Off | +2.804 | +1.740 | +1.198 | +1.122 |
| Spare | +1.980 | +1.379 | +1.069 | +0.536 |
| AB | +2.725 | +1.712 | +1.201 | +0.920 |
| CD | +1.150 | +1.881 | +0.809 | +1.387 |

With the loops on CD I finished the live calls sooner on Even,
10.404 instead of 17.756 µs on AB. The saving was smaller because
stock PostgreSQL sped up more. I wouldn't read small differences
as precise. Even the two labels for the original statement on the
stock build differed by +0.964 µs on Spare, Even.

The loops were a separate experiment. In Half on the stock build
they used 33.97 CPU µs per call on AB and 13.31 on CD. That averages
over both mixes and both statements, including the loops' startup.
Their delays are in the elapsed times. Their CPU time is separate.

Across all positions and builds the 17,280 loops used 1,859.7 CPU
seconds. I could account for [between 1,765.8 and 1,833.0](clocks.md)
inside the timed blocks. Moving a loop changes contention and
scheduling too. This doesn't measure VM exit time or predict a
[direct Linux run](../hosts/ready/one.md).

With [pgbench and one connection](ends/README.md), I also moved
one loop at a time. Moving both saved more than the two individual
savings added together at the default idle setting.

## Check the records

I used 576 Workbench clusters, 73,728 blocks and 70,778,880 calls
in eight boots. Each position saw both orders and all twelve update
histories. I excluded [two failed pilots](clocks.md) and a separate
successful pilot. Run these here in a full checkout.

```sh
python3 -B -m unittest -q
python3 -B check_jobs.py
python3 -B figure.py
```

[Records](samples) · [All groups](tables/groups.csv) · [CPU budget](tables/budget.csv)
