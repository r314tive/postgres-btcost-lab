# Why did 125 matches trip a limit of 128?

I analyzed 12,000 rows on 189 pages. While another connection
was updating code 7, the heap grew to 195 pages. The writer
hadn't committed. I still saw 125 matches on `ver = 7`.

My [patch](../../rules/patches/kfixed.patch) multiplies the
frequency by the estimated row count. I get
125 / 12,000 × 12,381 = **128.97**. That's enough to skip the
second index. With more updates it took just 122 matches.

| Updates | Pages | Last count tried | Estimate | First skipped | Estimate |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 473 | 195 | 124 | 127.94 | 125 | 128.97 |
| 715 | 199 | 121 | 127.40 | 122 | 128.46 |

I [predicted](plan.md) both cutoffs from earlier runs. I checked
the actual rows, frequencies, pages and [plans](tables/plans.csv).
The estimates above are my reconstruction. Both limits belong to
the patch. PostgreSQL has no such rule here.

Without statistics on `ver`, the second index worked through 128.
At 129 the executor tried it and fell back in 17,280 of 552,960
live calls on code 7 per history and idle setting. That's one in
32. With statistics it never opened the second index at 129.

## Did it pay to skip?

I ran four readers. One did all 240 lookups on code 7. The
others did 720 on code 8. I took the time to the last reply
and divided by 960. Times are µs per completed call.

On each connection I subtracted live time from time on the
original plan. The table shows how much that saving changed
when I included `ver` in ANALYZE. Live calls pay for the choice,
discarded work and fallback. Step compares the change at the
first skip with the change one match earlier.

| Updates | Matches | Idle | One fewer | First skip | 95% interval | Positive | Step |
| ---: | ---: | --- | ---: | ---: | --- | ---: | ---: |
| 473 | 125 | Default | +0.029 | +1.984 | +1.400 to +2.511 | 6/6 | +1.955 |
| 473 | 125 | Poll | +0.198 | +0.645 | +0.207 to +1.071 | 5/6 | +0.447 |
| 715 | 122 | Default | −0.146 | +0.313 | −0.181 to +0.799 | 4/6 | +0.458 |
| 715 | 122 | Poll | −0.004 | −1.437 | −1.830 to −0.950 | 0/6 | −1.433 |

![Change in warm saving across both cutoffs. The sign reverses at 122 with polling.](entries.svg)

I expected a gain in all four cases. With polling at 122 I lost
time on every schedule. Even with the index choice recorded,
switching was worth 2.202 µs on that build. Choosing cost
1.132 µs. Skipping gave up the saving as well as the cost.

## Include ANALYZE

I added one measured ANALYZE per 100,000 calls to each live
time. Both indexes were present. I used warm prepared statements.
Without and With refer to statistics on `ver`. Saved is the
difference between those two times. The last column also accounts
for the change in time on the original plan.

| Updates | Matches | Idle | Extra ANALYZE, ms | Without, µs | With, µs | Saved, µs | Change in saving vs original, µs |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 473 | 125 | Default | +0.550 | 32.794 | 31.171 | +1.623 | +1.979 |
| 473 | 125 | Poll | +1.036 | 9.065 | 8.539 | +0.526 | +0.634 |
| 715 | 122 | Default | +1.149 | 32.693 | 32.195 | +0.498 | +0.301 |
| 715 | 122 | Poll | +1.651 | 8.752 | 10.230 | −1.479 | −1.453 |

At 125 on Default the interval for Saved was −0.242 to +3.445 µs.
Even after skipping, the warm call cost 0.372 µs more than on
unmodified PostgreSQL. At 122 on Poll the interval for Saved
was −2.037 to −0.951 µs.

[Times and controls](times.md) · [Change the charge](refresh.html)
(save the file and open it locally)

## Same 128 matches

After seeing the first pair I made [one more prediction](same.md).
At 128, take the gain from including `ver` after 473 updates minus
the gain after 715. Subtract the same difference at 129. Use the
last column's definition and leave out schedules 1 and 2.

| Idle | 3 | 4 | 5 | 6 | Mean | 95% interval | Positive |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| Default | +0.417 | +1.554 | +1.822 | +0.696 | +1.122 | +0.557 to +1.688 | 4/4 |
| Poll | −0.037 | +0.813 | +1.869 | +1.918 | +1.141 | +0.388 to +1.893 | 3/4 |

Both means reached 1 µs. Both intervals include values below 1.
Using [just the live times](same.csv) gave −0.744 and +0.292 µs.
The original times matter here.

I also tried this on [six new schedules on Ubuntu](../ubuntu/README.md#same-number-of-matches).
There I got +1.942 µs, with all six above 1.

## Check the result

I used six pairs of [Linux guest](../../hosts/lab.md) boots on a
shared host. I checked 1,536 timed Workbench clusters and
377,487,360 calls. I repeated the last pair after a
[host restart](interruption/README.md). I kept the extra boot
and the controls separate.

The intervals use all 46,656 ways of drawing six whole schedules
with replacement, or 256 for the four above. I kept each pair
together. From `engine/matches` with Python 3.10 or later, run

```sh
python3 -B after_restart.py
python3 -B figure.py --limit
python3 -B refresh.py
python3 -B same.py
```

[Default](default/samples) · [Poll](poll/samples) ·
[Predictions](tables/predictions.csv) · [Intervals](tables/estimates.csv) ·
[Run on Linux](linux.md) · [16, 64 and 112 matches](../README.md)
