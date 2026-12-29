# Reading the differences

The [protocol](protocol.md) fixes the comparison. I wrote down these
calculation details after the controls, during the first width run.
I hadn't computed any of the new timing differences yet.

## One number per epoch

In each cluster I average four blocks of one kind. Then I average the
two clusters for a given history and build in the forward and reverse
order. I give each of the twelve histories the same weight. All the
differences use the same six epochs.

I report the mean and the 1,167th and 45,490th sorted estimates out of
46,656, counting from one. That leaves 1,166 in each tail. For a ratio
I divide again after resampling. A repeated epoch brings along all its
histories, both orders and every build. The block count is no measure
of the number of independent repeats.

The primary estimate uses B. I compute the same comparison on A and on
B minus A within a cluster. The median check first takes the median of
the twelve cluster observations for each history, build and mix, then
the mean over histories. For B minus A I subtract before taking the
median. For all three versions I express the change in saving relative
to the time for B on kpool with the even mix.

## What costs time?

Times are elapsed microseconds per completed call in a block.
With four readers working at once a block lasting 9.6 ms for 960 calls
gives 10 µs/call. No individual call has to take 10 µs.

- Comparing with native includes the change to batch storage.
- Comparing with kpool keeps that storage. The clock includes choosing
  an index and following through, including a return to the original plan.
- A minus B compares the two statements in the same cluster. With
  only key 8 I can see what I paid when the extra choice was of no
  use. This includes any effect of the wrapper on the rest of the scan.
- At 100 million calls each microsecond saved is 100 seconds. Subtract
  the difference in [training costs](../confidence/tables/training-cost.json)
  once. I used the same training runs for the table and the linear rule.
  The latter has a further calibration step. I give a break-even volume
  for a positive saving and a positive extra cost only.

[Separate check with the path known in advance](../price/protocol.md)

## Four readers

For the placement check I use B and average the two mixes and four
builds equally. I compare Paired with Four inside a cluster. For each
client and its backend I take the change in time spent runnable on the
queue, sum over all four pairs and divide by the number of calls.
The same calculation gives CPU time. The parent reads the counters
outside the block. The readings include some work at the boundaries.
A shorter queue needn't mean less elapsed time.

Long and Plain each have a comparison with Wide in the same cluster.
For the gap I apply the same difference in savings as for the whole
block. I also look at which reader finished last. In a packed block
the busy readers are the ones with at least one call on key 7.

[A further check with one backend per CPU](../placement/protocol.md)

These are secondary measurements. I use the intervals to see the
spread over epochs and keep the original four-reader question separate.
The guest shares a machine with other work. Its counters can't isolate
the time a virtual CPU spent waiting on the host.

## The old median

After the first epoch I added an exploratory check on run length.
The [earlier comparison](../readers/protocol.md) used three shuffled
orders with their reverses. I take [all twenty triples](triples.py)
of the six new epochs and repeat that median calculation on each.
I keep the forward and reverse order together. These subsets overlap.
Only 1-2-3 and 4-5-6 make up the first and second halves in time.

After the second placement run I added a count of the clusters in
which the left condition took less time. I also compare the saving
between opposite orders inside one epoch and history. I report the
mean and median absolute difference in µs per completed call. These
are descriptive checks on variation.
