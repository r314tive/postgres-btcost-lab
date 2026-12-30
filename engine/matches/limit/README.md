# ANALYZE and the two limits

I have checked 5 of the six schedules in the [plan](plan.md).
I keep all the runs here, including misses. These records are
incomplete. I will calculate the intervals after the sixth schedule.

| Series | Timed clusters | Measured calls |
| --- | ---: | ---: |
| [default](default/samples) | 640 | 157,286,400 |
| [poll](poll/samples) | 640 | 157,286,400 |

I excluded the separate controls from these counts. This is a
[Linux guest](../../hosts/lab.md). The cost of the decision is in
the live calls.

From `engine/matches`, check the records above with Python 3.10+
without a server.

```sh
set -e
for run in default poll
do
  for stage in jcheck j1 j2 j3 j4 j5
  do
    python3 -I -B analyze_column.py "limit/$run/samples/$stage" --read
  done
done
```

The full [reader](../check_limit.py) requires all six schedules.
[Additional check at 128](same.md) · [Run locally](linux.md)
