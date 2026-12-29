# Where did the saving go?

In the [first test](../readers/README.md) I gave one of four
readers all 240 calls on key 7. The other three got 240 calls
each on key 8. I saved 0.816 µs per completed call. I repeated
the test and lost 0.229.

With the [two thresholds](../rules/README.md) the reader on key 7
finished last in 218 of 288 blocks the first time and 219 the next.
On the original plan with the same batch allocator it was 230
and 233. I counted ties as last.

## When did that reader finish?

I split the time from release to the last reply into three parts.
I kept the same [middle two clusters](../readers/protocol.md#compare)
as in the original medians. I divided all three times by 960.
I included the time to choose and to return to the original scan.

| Time saved, µs per completed call | First | Repeat |
| --- | ---: | ---: |
| Until the reader on key 7 finished | +0.925 | −0.136 |
| From there until all four finished | −0.108 | −0.092 |
| Collecting the last reply | −0.0012 | −0.0005 |
| Total | +0.816 | −0.229 |

The time saved up to that reader's finish fell by 1.061 µs.
The saving on the whole block fell by 1.045 µs. I subtracted
before rounding. The second row is zero whenever that reader
finishes last.

I also timed a statement that used the original plan on both
builds. For the first row above I got +0.450 and −0.434 µs
on that statement. A similar shift was possible without
changing the index. I didn't record which CPUs the processes
ran on in those two tests.

When I subtracted the original statement's time inside each
cluster before taking medians, the total saving on this mix
was +0.350 and +0.213 µs. The [comparison between mixes](../readers/control.md)
still left room for a loss.

## Same four CPUs

I repeated the calculation on [six later runs](results.md#the-last-reply).
I took the range of six estimates, using means as in that test.
Again one reader got all 240 calls on key 7.

| Range of savings, µs per call | Four shared CPUs | One CPU per client and its backend |
| --- | ---: | ---: |
| Until the reader on key 7 finished | −0.638 to +3.347 | +1.125 to +1.265 |
| From there until all four finished | −0.649 to −0.060 | −0.009 to +0.006 |
| Whole block | −1.227 to +2.792 | +1.128 to +1.273 |
| Whole block with the original plan on both builds | −1.447 to +2.504 | −0.051 to +0.038 |

In the last row neither build switched indexes. The range was
much smaller there too. The endpoints can come from different
runs.

This is a check I added after seeing the results. Run
`python3 -B finish.py` here to read the saved worker clocks.
In the [table](finish.csv), `seven` includes the start delay,
`after` measures the wait for any remaining reader and `collect`
measures the time from the last finish to the parent's clock.
`start` and `others` are separate checks on the start of the
reader on key 7 and the average finish of the other three.

[The other split of the same clock](protocol.md#the-earlier-runs) · [The two orders](variation.md) · [What if I exchange two backends?](../placement/README.md)
