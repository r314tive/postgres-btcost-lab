# Does it matter which pair runs first?

I added this question after w3 and before w4. I had also looked at
p1 and p2. It doesn't change the [original comparison](protocol.md)
or the number of runs.

Four readers, two thresholds against the same allocator. The columns
show the change in saving when all calls on key 7 went to one reader.
Each pair contains one block per statement and mix. Both statements
were already warm. The order is AB, BA, BA, AB or its inverse.

| Run | Pair 1 | Pair 2 | Pair 3 | Pair 4 | All, µs/call |
| --- | ---: | ---: | ---: | ---: | ---: |
| w1 | +2.237 | +0.757 | +0.139 | +0.414 | +0.887 |
| w2 | +0.301 | +1.047 | +0.908 | +0.664 | +0.730 |
| w3 | −3.371 | +0.036 | +0.112 | +0.624 | −0.650 |

In the reverse order of w3, on the history called `long`, the four
kpool blocks on B with key 7 packed took 8.6, 24.9, 29.4 and 29.1 µs
per completed call. The plan was the same. In the first block the
combined CPU time of the clients and backends was also much smaller.

## Check the second half

Use w4, w5 and w6 separately from the first three epochs. Keep all
four pairs in the main result. For this check compare the first pair
with the mean of the next three. Call these F and L. Use both order
directions on all twelve histories and give them equal weight.
Look at the same two builds, both mixes and B at four readers.

1. I expect the gap between last and mean finish to be larger in F
   and summed CPU time to be lower. Check the signs in each epoch.
2. I expect more variation in D early. Compare the absolute difference
   between the forward and reverse D for each history, averaged over
   histories. A single block naturally has more noise than an average
   of three. Compare pair 1 with each later pair separately too,
   averaging the three absolute differences.
3. At four readers with pairs of processes pinned to the same CPU,
   I expect less of that extra early variation. Compare Paired with
   Wide inside p4, p5 and p6. Also look at the effect of running A
   first instead of B first. The busy reader rotates between pairs.

## Observe placement

In the [separate placement test](../placement/protocol.md) compare
the ends of the socket before and after each block. My prediction is
more pairs on the same CPU at the start of the first pair of blocks
than at the start of the later pairs in Wide. Compare this with the
fixed masks. The two snapshots don't tell us where every call ran.

These are checks of a possible explanation. There are only three
remaining width epochs and this observation suggested the split.
I won't use it to pick blocks or to change the decision rule.
