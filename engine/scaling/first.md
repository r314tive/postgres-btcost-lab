# The first pair

I ran both statements before timing them. Then I timed four pairs
of blocks. In the third run the first pair changed the sign of the
whole result. I [set aside the last three runs](order.md) to check
whether the first pair behaved differently.

Each number below is the change in saving when I moved all the calls
on key 7 to one of four readers. I used the same batch allocator on
both sides. A positive number favors packing, in µs per completed call.

| Run | First pair | Next three | All four |
| --- | ---: | ---: | ---: |
| 1 | +2.237 | +0.437 | +0.887 |
| 2 | +0.301 | +0.873 | +0.730 |
| 3 | −3.371 | +0.257 | −0.650 |
| 4 | +1.544 | +0.255 | +0.577 |
| 5 | +0.618 | +0.180 | +0.290 |
| 6 | +0.041 | +0.376 | +0.292 |

I kept all four in the [main comparison](README.md).

## Runs 4 to 6

Each run has two orders. For each history I took the absolute
difference in the change in saving between the two orders. I did
that separately for each pair before averaging.

| µs per completed call | First pair | Mean of pairs 2 to 4 |
| --- | ---: | ---: |
| Difference between orders | 6.36 | 2.34 |
| Last finish minus mean finish | 5.07 | 2.35 |
| Sum of client and backend CPU time | 65.15 | 78.17 |
| Elapsed time | 25.28 | 27.58 |

The first pair had more variation, a larger gap and less summed CPU
time in each of the three runs. It finished **sooner** on average.
If I average the last three pairs before taking the absolute
difference between orders, I get 1.75 µs.

The first pair includes A, which keeps the original scan, and B,
which can change the scan on kfixed. For B I got a difference between
orders of 8.42 µs when B ran first and 4.30 when A ran first.
The starting arm rotates with the history and run. It also affects
which mix comes first. This split can't isolate the effect of arm
order alone.

I also ran just the two mixes on four readers with different CPU
assignments. These are p4 to p6, on the same twelve histories.

| Difference between orders, µs/call | First pair | Mean of pairs 2 to 4 |
| --- | ---: | ---: |
| Six shared CPUs | 6.74 | 2.63 |
| One CPU per client and its backend | 0.45 | 0.47 |

The extra variation in the first pair was smaller with the fixed
pairs in each of the three runs.

## Unmodified PostgreSQL

The pattern was there even on the server without a choice of index.
At four readers the first and last timed blocks had the same mix
distribution across the six runs. Both statements used the same plan.

| Block | Elapsed | Last minus mean | Summed CPU, µs/call |
| ---: | ---: | ---: | ---: |
| 1 | 24.32 | 8.96 | 52.33 |
| 2 | 24.87 | 8.94 | 53.74 |
| 4 | 24.79 | 3.10 | 70.45 |
| 8 | 25.97 | 2.16 | 76.25 |
| 16 | 27.09 | 1.83 | 79.62 |
| 32 | 27.42 | 1.49 | 80.91 |

CPU time can overlap across processes. These clocks alone don't
show which CPU ran each end of a connection. I added
[a separate test for that](../placement/README.md#when-the-processes-could-move).

[Each pair](tables/order.csv) · [Block order](tables/sequence.csv) · [Calculation](early.py)
