# How I read the trace

I used the [same guest](../hosts/lab.md) and four Workbench clusters
per boot. Each combined one update history (`long` or `drift`) with
one server (unmodified or two thresholds). I traced five blocks
per cluster. I used the same PostgreSQL, Workbench and libpq binaries
as in the [placement runs](../hosts/protocol.md).

The [client](capture.py) has [two extra calls](markers.c) outside
its clock. These tell a separate [recorder](recorder.py) when to
read a fresh tracefs instance. This recorder ran as root in a
disposable guest with no network. I used no host tracing.
The Linux kit doesn't contain the recorder.

I started the recorder first in each new guest. I ran `capture.py`
as uid 1000 with `$HOME/r` from the [build](../hosts/build.md).
I used `tcheck` in each pilot and `t1` on the four later boots.
I copied `/run/bt-events` into `$HOME/rec/sample` after both
processes exited. The reader checks this particular kernel, trace
format, machine and set of binaries.

## What matched

There were 1,966,080 measured calls. I turned on tracing for
76,800 of them. I checked the two boundary markers, the client's
elapsed time, the CPU masks, the processes released by the parent,
the switch order and the per-CPU entry counts.
There were no overruns or dropped events.

I saw 111,697 attempts by a client to wake its own backend or
vice versa. I matched 111,694. In [one block](traces/p1/13.txt.gz)
the client woke the backend three times while the guest still
had that backend scheduled. Each time I saw another wakeup before
a switch to it. I left these three out of the intervals and kept
all 960 calls in the denominator. The first was at 43.528709 s.
The next two were at 43.537094 and 43.539881 s.

The [two pilots](tables/pilots.csv) each had one incomplete match.
I excluded both pilots from all estimates.

## A second look

I did the following two checks after seeing the results.

**Idle intervals.** The trace printed microseconds. I first read
events in file order. For 29 matches the file hadn't established
the idle state of the target CPU yet. For [a stricter count](tables/idle.csv)
I also set aside wakeups printed in the same microsecond as any
idle transition on that CPU. These two exclusions can overlap.

On separate CPUs with one reader at the default setting I set
aside 23 ties. Wakeups during clear idle intervals covered 47.37
of the 47.45 µs per call before the runnable event. With polling,
10,061 of 15,348 matches tied. There an idle interval can mean
spinning. I can't tell whether the host was running a vCPU from
these events.

**The rest of the block.** For one connection I removed the matched
intervals. I split the remaining time by which endpoint the guest
had scheduled. I used the outgoing task on the first switch to
recover the initial state on each CPU.

| Outside the intervals, µs per call | Default same | Default apart | Poll same | Poll apart |
| --- | ---: | ---: | ---: | ---: |
| Client only | 3.43 | 11.12 | 5.81 | 3.04 |
| Backend only | 12.36 | 41.21 | 22.38 | 20.38 |
| Both | 0.00 | 0.34 | 0.00 | 0.66 |
| Neither | 0.03 | 0.05 | 0.01 | 0.01 |

On the default guest, 28.85 of the remaining 36.89 extra µs came
when only the backend was scheduled. This can include kernel work,
interrupts and time away from a physical CPU. I can't assign it
to the index scan.

[Matching](events.py) · [Time accounting](window_time.py) ·
[Checks](check_wake.py) · [Results](README.md)
