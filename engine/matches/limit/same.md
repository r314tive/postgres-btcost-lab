# Same 128 matches, different update histories

I looked at the first pair of [column list runs](plan.md).
At 128 matches, including `ver` in ANALYZE kept the original index.
Omitting it let the rule use the second. At 129 both read from
the original index.

How much is it worth to avoid that switch? I expect a larger saving
after 473 updates than after 715. The second index has the same
number of matches. The first index has more versions of code 7
in the second history.

## One additional prediction

Use Packed. On the same connection take the time on the original
plan minus the average time on the two live statements. Subtract
the time for one ANALYZE per 100,000 calls. Use the same estimate
of that time as in [the plan](plan.md).

Call the result with `ver` included minus the result without it
the gain from the column. Positive means I saved more by including
the column.

| Gain at 128 in the first pair, µs | 473 updates | 715 updates |
| --- | ---: | ---: |
| Default | +2.864 | +1.256 |
| Poll | +1.239 | −1.285 |

Subtract the gain after 715 updates from the gain after 473.
Do the same at 129, then subtract that difference as a control.
For the first pair I got about 1.71 µs on Default and 1.83 on Poll.

I expect **at least 1 µs per completed call** on average for each
idle setting on schedules **3 through 6**. Schedule 2 had already
started when I wrote this. Leave schedules 1 and 2 out of this
prediction. Keep all six for the original comparisons.

Try the same prediction separately on all six schedules with
the [Ubuntu kit](../linux.md) in a fresh guest at the default
idle setting. Keep the controls out. Check the index choices
on every table. Keep the observations when the prediction misses.

## Limits

Show each schedule and resample whole schedules with replacement.
Use all 256 ordered draws for four observations and 46,656 for six.
Show 95% intervals. Four schedules give little information about
other boots. Also show the comparison using just the live times
and the ANALYZE charge, and the result for code 8 alone.

At 129 the extra scan can still open and go back to the original
one. I kept its cost. Within each history the key sequence and
release order are the same at both counts. They can differ between
histories. This check compares two fixtures on one host. It doesn't
isolate a cost per update.
