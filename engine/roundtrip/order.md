# Do the two orders agree more often?

I looked at the first two runs of the [repeat](stopped.md). With
four readers and six shared CPUs I got less disagreement at a
window of eight. With four CPUs and every connection crossed I got
more. Here are the numbers I had when I wrote this down. Run 3
was under way. I hadn't read its measurements.

| Mean absolute difference between orders, µs/call | First run, 1 | First run, 8 | Second run, 1 | Second run, 8 |
| --- | ---: | ---: | ---: | ---: |
| Six shared CPUs | 2.339 | 1.248 | 2.715 | 1.292 |
| Together | 0.428 | 0.158 | 0.795 | 0.587 |
| Across | 0.768 | 0.957 | 0.689 | 1.209 |

## Runs 3 to 6

Use the lookup with the same batch allocation on both sides. Take
the difference in saving between Packed and Even as in the
[width test](../scaling/variation.md). Take the absolute difference
between the two orders for each history. Average over the twelve
histories. Keep the two windows together in each comparison.

I expect less disagreement at eight on the six shared CPUs and more
at eight on Across. For each of the two predictions check the sign
of the mean over the four remaining runs and show each run. I don't
expect these four to tell me how often the sign will hold elsewhere.

## Subtract the control

On the six shared CPUs at a window of one I tried subtracting the
change in saving on Result from that on the lookup in the same
clusters. I subtracted before comparing orders. The differences
fell from 2.339 to 1.942 and from 2.715 to 2.387. I expect a
smaller mean here too. This check uses extra statements. I didn't
subtract their times from the cost of the lookup.

Show the same comparisons for the other reader counts and layouts.
Keep all six runs in the [original comparison](protocol.md).
There is no change to the client or the schedule.
