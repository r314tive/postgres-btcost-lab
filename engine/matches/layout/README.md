# Two insert orders

I have checked 3 of the six schedules in the [plan](plan.md).
I will calculate the intervals after the sixth schedule.

| Series | Timed clusters | Measured calls |
| --- | ---: | ---: |
| [default](default/samples) | 192 | 47,185,920 |
| [poll](poll/samples) | 192 | 47,185,920 |

The counts exclude the [failed control](pilot.md) and the two
new controls. This is a
[Linux guest](../../hosts/lab.md). The cost of the decision is in
the live calls.

From `engine/matches`, check the records above with Python 3.10+
without a server.

```sh
set -e
for run in default poll
do
  for stage in gcheck g1 g2 g3
  do
    python3 -I -B heap_order.py "layout/$run/samples/$stage" --read
  done
done
```

The full [reader](../check_heap.py) requires all six schedules.
[Run locally](linux.md)
