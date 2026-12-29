# What if I knew the index in advance?

I let the [two thresholds](../rules/README.md) choose an index for
each of two keys. Then I timed the same prepared statement with
the answer already recorded. Both versions opened the original
scan first. The data stayed fixed.

With four readers I gave each reader 60 calls on key 7 or gave one
reader all 240. I divided the time to the last reply by 960.

| µs per completed call | Even | Packed |
| --- | ---: | ---: |
| Saved with the answer recorded | +0.131 | +1.011 |
| Extra time to choose | +0.165 | +0.586 |
| Saved after choosing | −0.034 | +0.425 |
| Saved on the build without the diagnostic | −0.084 | +0.409 |

The first row still pays for a lookup of the recorded path and for
the scan wrapper. The first three rows use the same diagnostic build.
The last row comes from the original kfixed. All four use the same
batch allocator and compare with the original scan or the recorded
choice on the same connection.

## Two identical arms

I also measured the extra time to choose where there was no shortcut.
On Packed I got **−0.123 µs**. Two identical arms, B and D, differed
by −0.268 µs. Their [95% interval](../scaling/reading.md) was
−0.394 to −0.153.

I had balanced the positions within each mix. I had linked the
order of the mixes to the order of the arms. Whenever Packed ran
in the first block, it ran B. It never ran D there. I had seen
[more variation early](../scaling/first.md).

The extra time on the diagnostic build was 0.586 µs with an interval
of 0.401 to 0.748. Subtracting the control gave 0.709 µs with an
interval of 0.509 to 0.911. I wouldn't quote one number for the
cost without this check.

[Count the positions](order.py) · [Both estimates](tables/adjusted.csv) · [I repeated this with each arm in every position](../rotation/README.md)

## Did I save time?

Here I use kfixed without the diagnostic. I compare the original scan
with the mean of B and D on the same connection. The clock includes
returns to the original plan. A positive entry means time saved.

| Readers | Even | Packed | Key 7 alone | Key 8 alone |
| ---: | ---: | ---: | ---: | ---: |
| 1 | −0.251 | −0.214 | +2.041 | −0.729 |
| 4 | −0.084 | +0.409 | +0.637 | −0.169 |
| 8 | −0.045 | +0.228 | +0.671 | −0.163 |

At one reader Even and Packed have the same keys in the same order.
They use separate connections. At four readers I got an interval of
−0.399 to +0.206 on Even and +0.078 to +0.659 on Packed. The
difference was +0.493 µs. This is a separate comparison from the
[one across builds](../scaling/README.md). Don't subtract the cost
of the choice again.

On Packed the four backends together used 0.226 µs **more** CPU time
per call on average. The interval for CPU time saved was −0.644 to
+0.127. The difference in the gap between last and average finish
accounted for +0.518 µs of the elapsed saving.

[All four arms](tables/rates.csv) · [Difference between mixes](tables/packed_minus_even.csv) · [Each run](tables/epochs.csv)

## How often did I give up on the second index?

On the diagnostic build I checked 13,271,040 live decisions against
the two recorded paths. Every choice agreed. On key 7 I used the
second index 2,903,040 times. I opened it and went back to the
original scan another **25,800** times. These were all on `drift`
and `hidden`. On key 8 I never opened it.

After run 1 I also split the single-key results by history. Here
are all six runs for key 7 alone at four readers. The last column
uses kfixed without the diagnostic.

| What happened on key 7 | Histories | Saved, µs/call | 95% interval |
| --- | ---: | ---: | ---: |
| Took the second index | 7 | +1.307 | +0.900 to +1.767 |
| Sometimes tried it, kept the original scan | 2 | −0.184 | −0.513 to +0.137 |
| Never opened it | 3 | −0.378 | −0.816 to +0.059 |

In the middle row the test opened the second index 5,760 times in
184,320 live decisions. The time includes the calls between attempts.
These histories differ in more than the decision.

[Openings](tables/openings.csv) · [Single-key blocks](tables/pure.csv) · [Each history](tables/histories.csv)

## Check the records

I used four control clusters and [288 timed clusters](tables/stages.csv),
53,084,160 calls. Run these here with Python 3.10 or later.

```sh
python3 -B order.py
python3 -B check_price.py
```

[Protocol](protocol.md) · [Workbench records](runs.tar.gz) · [Reproduction](replay.md) · [One to twelve readers](../scaling/README.md)
