# The same 112 matches on 29 pages or two

I changed the insert order before building either index. With
715 updates on code 7 and 112 matches, I **lost 0.282 µs** per
completed call against unmodified PostgreSQL on Spread. On Close
I **saved 0.605 µs**. These are averages on the default idle setting.

The two live times were 31.710 and 31.309 µs. PostgreSQL's own
time went from 31.429 to 31.914. The difference in savings was
0.887 µs. I can't attribute all of it to the live statement.

## What moved?

I kept all 12,000 rows and changed 216 insert positions.
After the calls, with the writer still open, I checked the values,
the order of the visible codes and the [tuple locations](tables/plans.csv).
Codes 7 and 8 stayed at (0,7) and (0,8).

| Matches on ver = 7 | Spread, pages | Close, pages |
| ---: | ---: | ---: |
| 64 | 29 | 2 |
| 112 | 29 | 2 |

This held in all 768 timed Workbench clusters. The rule chose
the second index on key 7 and the original index on key 8.

## Did I save more?

On each connection I subtracted live time from time on the
original plan. One of four readers got all 240 calls on key 7.
I divided the time to the last reply by 960. The choice,
discarded work and fallback count. Times are µs per completed call.

![Saving against the original statement on the same connection in both layouts, at 64 and 112 matches.](entries.svg)

I [expected](plan.md) at least 1 µs more saving on Close.
All four means reached that mark on Default. None did on Poll.
The change was positive on 45 of 48 comparisons across the six
schedules. The intervals below are for the paired changes.

| Updates | Idle | Matches | Spread | Close | Change | 95% interval | Positive |
| ---: | --- | ---: | ---: | ---: | ---: | --- | ---: |
| 473 | Default | 64 | −1.062 | +0.038 | +1.100 | +0.669 to +1.538 | 6/6 |
| 473 | Default | 112 | −2.058 | −0.682 | +1.377 | +1.032 to +1.665 | 6/6 |
| 473 | Poll | 64 | +0.675 | +1.409 | +0.734 | +0.350 to +1.118 | 5/6 |
| 473 | Poll | 112 | −0.659 | +0.066 | +0.725 | +0.235 to +1.112 | 5/6 |
| 715 | Default | 64 | +0.583 | +1.894 | +1.311 | +0.884 to +1.746 | 6/6 |
| 715 | Default | 112 | −0.333 | +0.789 | +1.122 | +0.522 to +1.785 | 5/6 |
| 715 | Poll | 64 | +2.714 | +3.515 | +0.801 | +0.596 to +1.041 | 6/6 |
| 715 | Poll | 112 | +1.444 | +2.422 | +0.978 | +0.644 to +1.312 | 6/6 |

At 473 updates and 112 matches on Default, Close still lost
0.909 µs against unmodified PostgreSQL. On the [replay build](times.md)
I saved 0.380 µs with the answer in hand. Choosing cost 1.335 µs.
I got a loss of 0.956 µs after subtracting the unrounded times.

## Are two pages enough to predict the cost?

At 112 matches I saved less than at 64 on both layouts, even
though the page counts stayed the same. The mean loss in saving
ranged from 0.719 to 1.342 µs. With only key 8 the largest absolute
change from moving rows was 0.242 µs.

The insert order can also change the statistics and the contents
of the indexes. I wouldn't assign a cost per page from this test.
I didn't pay to reorder a live database.

[Live times and controls](times.md) · [Estimates](tables/estimates.csv) ·
[Each schedule](tables/prices.csv)

## Check the records

I used six pairs of [Linux guest](../../hosts/lab.md) boots on a
shared host, with 188,743,680 timed calls. I resampled whole
pairs and used all 46,656 ordered draws with replacement.
The [failed control](pilot.md) and two new controls
don't enter the averages.

From `engine/matches` with Python 3.10 or later, run

```sh
python3 -B check_heap.py
python3 -B figure.py --layout
```

[Default](default/samples) · [Poll](poll/samples) ·
[Predictions](tables/predictions.csv) · [Run on Linux](linux.md) ·
[Earlier counts](../README.md) · [Repeat on Ubuntu](../ubuntu/README.md#two-insert-orders)
