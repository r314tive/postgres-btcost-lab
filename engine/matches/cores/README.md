# Six processors on three or six cores

I checked three of the six schedules in the [plan](plan.md). D is
the default idle setting in the guest. P is `idle=poll`. I gave the
six QEMU threads logical processors on six or three physical cores.
I'll calculate the intervals after the sixth schedule.

| Series | Timed clusters | Measured calls |
| --- | ---: | ---: |
| [d6](d6/samples) | 144 | 35,389,440 |
| [d3](d3/samples) | 144 | 35,389,440 |
| [p3](p3/samples) | 144 | 35,389,440 |
| [p6](p6/samples) | 144 | 35,389,440 |

I excluded the separate controls from these counts. This is a
[Linux guest](../../hosts/lab.md). The cost of the decision is in
the live calls.

From `engine/matches`, check the records above with Python 3.10+
without a server.

```sh
set -e
for run in d6 d3 p3 p6
do
  for stage in vcheck v1 v2 v3
  do
    python3 -I -B probe.py "cores/$run/samples/$stage" --read
  done
done
```

The full [reader](check_cores.py) requires all six schedules.
