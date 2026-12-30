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

## How I'll finish the test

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
