# Where did 88 µs go?

I put one client on a different guest CPU from its PostgreSQL backend.
A lookup took **87.65 µs longer**. I could see **50.76 µs** of that
difference between two processes waking each other and the guest
scheduler switching to the other process.

Most of those 50.76 µs came *before* Linux reported the other
process runnable. Looking only at the time waiting on the run queue
would miss that part.

I traced [two pairs of boots](protocol.md) separately from the
[untraced measurements](../hosts/README.md). These times include
the cost of tracing. Everything I saw was inside the guest.

## One connection

I subtracted time on the same CPU from time on separate CPUs.
For each direction I followed `sched_waking` to `sched_wakeup`
to `sched_switch`. I took the union of the intervals within each
connection and divided by 960 calls.

| Extra time per call, µs | Default | Poll |
| --- | ---: | ---: |
| Before the runnable event | +47.13 | +1.40 |
| From runnable to switch | +3.63 | +0.13 |
| Outside these intervals | +36.89 | −4.11 |
| Total | +87.65 | −2.58 |

The total was +87.16 and +88.15 in the two default boots.
With polling I got −12.43 and +7.27. I wouldn't infer which
placement wins with polling from these two runs.

In a [second look](account.md) I checked the idle events. On separate
CPUs at the default setting, 15,275 of 15,324 matched wakeups
started with the other CPU in an idle interval. I left out ties.
With polling more than half the events tied.

[Per boot](tables/means.csv) · [Both directions](tables/events.csv) ·
[Time outside the wakeups](tables/idle.csv)

## Four connections

I moved each backend to the next CPU. The four clients stayed put.
The first row divides elapsed time to the last reply by 960.
The next three rows follow each reader for its own 240 calls and
average over readers.

| Extra time, µs | Default | Poll |
| --- | ---: | ---: |
| Block time per completed call | +21.28 | +2.50 |
| Reader loop per call | +84.72 | +9.48 |
| Of which, before runnable | +23.41 | +1.69 |
| Of which, runnable to switch | +25.27 | +6.21 |

With four clients a substantial part came *after* the runnable
event. At the default setting, most of that was on the way back
to the client. The readers overlap, so adding their times
would overstate the cost to the block.

[Comparison](tables/comparison.csv) · [Each connection](tables/connections.csv) ·
[Request and reply](tables/directions.csv)

## Check the records

From this directory in a full checkout, run

```sh
python3 -B -m unittest -q
python3 -B check_wake.py
```

I kept [the traces](traces) with the Workbench records. The checks
read all 16 clusters and 80 traced blocks, plus two separate pilots.
[What matched](account.md) · [What I ran](protocol.md)

For a comparison on another machine, use the [Linux kit](../hosts/linux.md).
That run needs no tracing or administrator access.
