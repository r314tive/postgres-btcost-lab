# Why I dropped the short CPU readings

I stopped before the eight measured boots. In the first six-cluster
pilot my check rejected a loop's CPU time. I kept the error, but
lost the readings on shutdown. I ran the same pilot again and
saved [the clock readings](rejected.csv) on failure. I exclude
both attempts.

The parent read each child's process CPU clock around one block.
In 52 of 720 differences the child appeared to use more CPU time
than elapsed time, even allowing 2 µs. The largest excess was
871.6 µs. All 180 lifetime totals from `wait4` fit inside their
wall clocks.

One possible explanation is delayed accounting. In Linux 6.12.115
the [process clock](https://github.com/gregkh/linux/blob/v6.12.115/kernel/time/posix-cpu-timers.c#L317-L351)
can use [task totals](https://github.com/gregkh/linux/blob/v6.12.115/kernel/sched/cputime.c#L296-L319)
without updating pending time on a different CPU. I didn't measure
the delay in updating a particular counter.

## Change before the next pilot

I removed the short CPU readings. I kept the same [positions,
orders and comparisons](protocol.md) and the original timer around
the calls. I charge both loops their entire user and system time
from [wait4](https://man7.org/linux/man-pages/man2/wait4.2.html).
This includes the pause before the first block.

A pair of loops spans four blocks, including both mixes and both
statements. I can't give each block its own CPU bill. I can check
whether a loop had to run during the four timed intervals.

Take one child. Its whole lifetime fits between starting the first
process and reaping the last. Call this span W. Let T be the sum of
the four timed intervals and C the child's total CPU time. A child
runs on at most one CPU at a time. At most W − T of its time could
fall outside the intervals.

```text
minimum inside = max(0, C − 2 µs − (W − T))
maximum inside = min(T, C + 2 µs)
```

I allow 2 µs for the two whole-microsecond counters. The bounds
assume the guest CPU and wall clocks run at the same rate. I add
the bounds for both children. A zero minimum leaves activity inside
the intervals unresolved. The check still rejects a child whose
total exceeds W by more than 2 µs.

## Did this affect the earlier pairs?

I checked the [six pairs of boots](../hosts/README.md) separately.
The elapsed results there use wall clocks. For the other counters
I read `/proc/PID/schedstat` around each block. Those processes
exchange requests and replies. The new background loops keep running.

I checked 2,101,248 individual process differences. In those records
CPU time alone never exceeded the query block. CPU plus time on
a run queue never exceeded the block plus the two sets of counter
reads. These checks would catch large discrepancies. They can't
show whether a smaller amount was charged to an adjacent block.

Run `python3 -B engine/hosts/check_counters.py` from the repository
root. This checks only the paired records, with controls excluded.
