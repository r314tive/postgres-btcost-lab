# The sixth pair

The Windows host restarted during the last Default run. The first
five pairs and the Poll boot of the sixth pair had already returned
their records. I had read the results from all eleven timed boots.

| First attempt | Timed clusters with receipts | Calls |
| --- | ---: | ---: |
| Five pairs | 1,280 | 314,572,800 |
| [Poll, schedule 6](poll/samples/j6) | 128 | 31,457,280 |
| [Default, schedule 6](stopped.json) | 0 | 0 |

The last console line says 20 out of 128. The return archive was
empty. I can't recover the times from a progress message. I kept
the last host counters and the progress lines. I won't count any
part of this boot.

## Plan after the interruption

Repeat the two controls. Repeat schedule 6 as a pair, Poll then
Default, with the same input disk, kernel, ten programs and seeds.
Use this whole pair with the first five for the [paired comparison](../plan.md).
The first Poll run belongs to a different host boot. Keep it
separate. I won't count seven Poll observations as six pairs.

For Poll alone, also show the means with the first completed run in
slot 6. Do this for the first refusals and the [prediction at 128](../same.md),
which uses schedules 3 to 6. Show the first five pairs separately.
Use UTC for the gap between host boots. Check the original monotonic
clocks within each host boot. Don't shift or reconstruct any clocks.

## Check the saved records

From `engine/matches` in a clean checkout, run

```sh
python3 -I -B analyze_column.py limit/interruption/poll/samples/j6 --read
python3 -I -B analyze_column.py limit/interruption/after/default/samples/jcheck --read
python3 -I -B analyze_column.py limit/interruption/after/poll/samples/jcheck --read
```

I repeated the controls on both idle settings. The same ten programs
passed on all 32 clusters. Both sets of controls stay out of the
timing estimates. [The reader](../../after_restart.py) keeps the
gap between the two runs of Windows out of elapsed times.

## Does it matter which Poll boot I use?

I averaged six schedules on Packed, changing only the sixth Poll
boot. I subtracted live time with `ver` from live time without it.
Each includes one ANALYZE per 100,000 calls.

| Saved per call, µs | First Poll boot at 6 | Repeat |
| --- | ---: | ---: |
| 473 updates, 125 matches | +0.670 | +0.526 |
| 715 updates, 122 matches | −1.552 | −1.479 |

Both ways I saved time at 125 and lost time at 122. To check the
second column of estimates, use the [repeat](../poll/samples/j6)
with the five earlier runs.

```sh
python3 -B check_limit.py --local limit/poll/samples --out poll-local
```

Read `paid_reduction` in `poll-local/predictions.csv`.

## Check all six pairs

I repeated the full pair as planned. Here I use the change in
saving against the original plan on the same connection. I charged
one ANALYZE per 100,000 calls. The last column uses schedules 3
through 5 or 3 through 6 for the [additional prediction](../same.md).

| Runs on Packed | At 125, µs | At 122, µs | 128 vs 129, µs |
| --- | ---: | ---: | ---: |
| Default, first five | +1.916 | +0.477 | +1.264 |
| Default, all six | +1.979 | +0.301 | +1.122 |
| Poll, first five | +0.484 | −1.655 | +0.881 |
| Poll, all six with the first Poll boot at 6 | +0.496 | −1.389 | +1.400 |
| Poll, all six with the repeat | +0.634 | −1.453 | +1.141 |

Using just live times and the charge, the Poll result in the
last column goes from +1.369 with the first boot to +0.292 with
the repeat. Default gave −0.744 µs. With four schedules a single
boot makes a difference.

```sh
python3 -B after_restart.py
```

[Each schedule](sensitivity.csv) · [Back to the results](../README.md)
