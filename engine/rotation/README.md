# What if I change the order?

I gave the same prepared statement two labels, B and D. With four
readers, B took 0.248 µs less per completed call. I gave it D's
positions in the schedule and it took 0.201 µs more.

![B minus D before and after the exchange, on two builds in each of six runs](swap.svg)

On both builds shown here the sign changed in four of the six runs
and in the mean. The [comparison by position](positions.md) was
−0.225 µs on kfixed, with a [95% interval](../scaling/reading.md)
of −0.316 to −0.118. On unmodified PostgreSQL it was −0.268 µs,
from −0.439 to −0.095.

I changed the order of the other statements too. I can't attribute
the whole difference to running first.

[Each run](tables/positions.csv) · [Order of the blocks](protocol.md) · [Earlier result](../price/README.md)

## Give each statement every position

I kept the same four readers, six guest CPUs and twelve histories.
Of the 960 calls in a block, 240 used key 7. I split those evenly
or gave one reader all 240. The figure above is for Packed.

I ran the [four arms](../price/protocol.md#take-four-readings)
in four rotations. At each position I kept the keys and the order in
which I released the readers. I rotated the labels.
On kfixed, B, C and D all make the same choice.

| Packed, µs per completed call | Old order | All four rotations |
| --- | ---: | ---: |
| B minus D | −0.248 | +0.037 |
| Mean of B and D minus C | −0.157 | +0.013 |

The intervals after rotation were −0.042 to +0.107 and −0.048 to
+0.077. I kept all blocks, including the first.

## What did the choice cost?

I repeated the rotations with [one change](../price/known.c). For C
I used the path recorded during warm-up. B and D still chose an index
on each call. Every version opened the original scan first. The clock
ran from release to the last reply.

| µs per completed call | Even | Packed |
| --- | ---: | ---: |
| Saved with the path recorded | +0.259 | +1.405 |
| Extra time to choose instead of replaying | +0.249 | +0.808 |
| Saved after choosing | +0.010 | +0.596 |

I subtracted before rounding. This prices the choice relative to
looking up one of two recorded answers. On Packed the interval for
the extra time was +0.728 to +0.889. Subtracting the control on
kfixed gave +0.795 µs, from +0.736 to +0.838.

All 17,694,720 live choices on the diagnostic build agreed with
the recorded paths. On key 7 I used the second index 3,870,720
times. I opened it and returned to the original scan another
34,560 times, all on `drift` and `hidden`. I never opened it on
key 8. The clock includes those returns.

[All four readings](tables/arms.csv) · [Openings and returns](tables/openings.csv) · [Each history](tables/histories.csv)

## Take the recording code out

Here I use the [two thresholds](../rules/README.md) on the original
kfixed build. First I subtract the mean of B and D from the time
for the original scan on the same connection. For the other rows
I compare the mean of B and D across builds.

| Time saved, µs per completed call | Even | Packed | Packed minus Even |
| --- | ---: | ---: | ---: |
| On the same connection | +0.048 | +0.578 | +0.530 |
| Against the same batch allocator | −0.060 | +0.516 | +0.576 |
| Against unmodified PostgreSQL | −0.015 | +0.573 | +0.587 |

Against unmodified PostgreSQL the [intervals](tables/comparisons.csv)
for the saving were −0.089 to +0.078 on Even and +0.411 to +0.744 on
Packed. This comparison includes batch reuse.

On the same connection the interval for the difference between
mixes was +0.468 to +0.595. Of the 0.578 µs saved on Packed,
0.562 came from [the gap](../scaling/protocol.md#the-earlier-runs) between the last
and average finish. On Even the interval for the saving ran from
−0.034 to +0.136.

With the thresholds I finished in 30.237 µs per call on Even and
33.011 on Packed. I saved more on the slower mix. This test has
more executions per cluster and a different order from the
[width test](../scaling/README.md).
I kept the two estimates separate.

[All intervals](tables/comparisons.csv) · [What the columns mean](replay.md#read-the-comparisons)

## Check the records

I used eight controls and [576 timed clusters](tables/stages.csv),
141,557,760 calls. Run these here with Python 3.10 or later.

```sh
python3 -B check_rotate.py
python3 -B swap.py
```

[Protocol](protocol.md) · [Workbench records](runs.tar.gz) · [Run it again](replay.md) · [The machine](../scaling/host.md)
