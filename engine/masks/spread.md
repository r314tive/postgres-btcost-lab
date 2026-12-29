# Does the disagreement move too?

In the [width test](../scaling/variation.md) on six guest CPUs
the two orders disagreed more at four readers than at three.
I expect to see the increase at three readers on four CPUs and
at two readers on two CPUs.

I wrote this down during m1. I had checked the control clusters
and the progress log. I hadn't read any timings from m1.

## Keep the reader counts the same

Take the [change in saving](../scaling/protocol.md#compare) on B.
Use all four blocks and compare the two orders of the same history
in the same run. Take the absolute difference first, then average
over the twelve histories. Call the result G.

Try each reader increment twice, once on the smaller CPU set and
once with two more CPUs available. The smaller set has room for
one CPU per active client and backend before the increment. The
larger set has room after it too.

| Readers | Smaller set | Larger set |
| --- | ---: | ---: |
| 1 to 2 | 2 CPUs | 4 CPUs |
| 2 to 3 | 4 CPUs | 6 CPUs |

For each row I expect G to increase on the smaller set. I also
expect the increase to be larger there than on the larger set.
At one reader both mixes have the same key sequence. At two they
differ on both CPU sets.

Report both increases and their difference, paired by run. Check
the signs of the means over all six runs. Use the same
[intervals](../scaling/reading.md). Repeat on A as a check and
show the earlier three to four comparison on six CPUs. I made no
change to the [queue prediction](protocol.md) or to the runs.

Time on the run queue can overlap across processes. These
predictions compare elapsed savings directly.

## After m1

I saw the increase in G on B at two readers on two CPUs,
three on four and four on six in the first run. I had also
seen the queue times on unmodified PostgreSQL. I hadn't read
the times in m2.

There is a simpler check. Keep only the unmodified server. Use
[the two prepared statements](../scaling/scale.c) on the same
connection. They have different names, baseq and testq. The client
sets a different application name before release. Both run the
same SQL and use the original scan.

Call the time for baseq minus the time for testq the apparent
saving. Calculate G again using this saving. I expect G to rise
over the same three reader increments, even though neither
statement can switch indexes. Check the signs of the means over
runs 2 to 6. Show run 1 separately and report all the signed
estimates too. This check uses existing blocks.
