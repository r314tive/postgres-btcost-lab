# Can I predict it with one reader?

I wrote this during w4. I had seen the first three epochs. I used
only [single-reader blocks](costs.csv) from w1, w2 and w3 for the
numbers below, before calculating the results for w4 to w6.

Let `a` be the time for key 7 alone and `b` the time for key 8 alone.
For each build and history I took the mean of 24 blocks on B for each
key. The two thresholds still pay for checking the other index.

Suppose the readers run independently. A reader with fraction `f` of
calls on key 7 takes `f a + (1 − f) b` per call. Each reader has one
nth of the calls. The last to finish sets the time for the block.

```text
even   = (a + 3b) / (4n)
packed = max(f a + (1 − f) b) / n
```

For the maximum I just need the two extreme fractions. The largest
is `min(1, n/4)` and the smallest is `max(0, 1 − 3n/4)`. With one
reader they are both a quarter. If key 7 costs more, its extra weight
in the last queue rises up to four readers. After four that queue
is already full and its length falls as `1/n`.

I subtract kfixed from kpool on each history and average. All numbers
are predictions in µs saved per completed call.

| Readers | Even | Packed | Change |
| ---: | ---: | ---: | ---: |
| 1 | −0.693 | −0.693 | 0.000 |
| 2 | −0.346 | −0.007 | +0.340 |
| 3 | −0.231 | +0.228 | +0.459 |
| 4 | −0.173 | +0.345 | +0.518 |
| 6 | −0.115 | +0.230 | +0.345 |
| 8 | −0.087 | +0.172 | +0.259 |
| 12 | −0.058 | +0.115 | +0.173 |

[By history](prediction.csv) · [Calculation](predict.py)

## How I'll check

Compare the predicted change with zero as a simple alternative.
At four readers take the mean of w4 to w6 for each history, then
the absolute error, then the mean of the twelve errors. Use the same
score at other widths and for Paired in p4 to p6. I expect the model
to do better than zero on Paired, where each client has a CPU to
share with its own backend. Also show the average prediction and
the observed change. Use all blocks, including the first.

This model ignores changes in the cost of a call when several clients
are running. It can't predict the variation between runs. It's a
check on these same twelve histories at a later time. Using it
elsewhere would require new measurements for the two keys.

[Primary comparison](protocol.md) · [First and later blocks](order.md)
