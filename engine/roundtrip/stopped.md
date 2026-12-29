# Why I stopped the first run

I stopped after the second of six schedules. I had already seen
the first schedule, including a smaller time difference between
Across and Together with eight calls outstanding. I kept
[all 150 clusters](first.tar.gz), including the six controls. I use
none of them in the estimates.

In [the first run](first.json) the client read a migration count
and then a CPU number. It did this twice, outside the timer.

```text
Before release       After the last reply
count   CPU          count   CPU
```

In x2 I got a change from CPU 1 to CPU 0 with no increase in the
count. This happened once in 202,752 pairs of readings. It was
client 0 in block 7 of group 4 in `results/x2/0026.json`, counting
from zero. There were six readers. They ran the statement without
a table at a window of eight. Both CPUs were allowed.

The [two readings](../placement/location.c) come from separate files.
A move between the last two reads could give this result. The record
can't tell me whether that's what happened.

## Start again

I changed [the order of the last two reads](../placement/surround.py)
for the repeat and the upcoming [mask test](../masks/protocol.md).
Now the migration counts surround both CPU readings.

```text
Before release       After the last reply
count   CPU          CPU     count
```

I kept the same check. I used new stage names, vcheck and v1 to v6,
and [new seeds](inputs.json) for the cluster order. I kept the SQL,
transaction boundaries, readers, masks, group order, clocks and
stop rule. The earlier [placement run](../placement/README.md)
keeps its original client. It passed the check.

Run `python3 -B stopped.py` here to reproduce the stop. The archive
includes 39,813,120 timed calls in x1 and x2. The count of 119,439,360
in the [protocol](protocol.md) is for one complete run.
