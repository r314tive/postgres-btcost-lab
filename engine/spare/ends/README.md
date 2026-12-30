# Which end of the connection?

I pinned pgbench to one CPU and PostgreSQL to another in a Linux
guest. I ran `SELECT 1` on a local socket. Two idle-priority loops
ran on two spare CPUs. I moved one loop, the other, then both.

Moving the first to the client saved 20.37 µs per transaction.
Moving the second to the server saved 23.09. **Moving both saved
71.86 µs**, 28.40 more than the sum. I saw the extra reduction in
all four boots. With `idle=poll`, moving either loop took longer.

| µs per transaction | Default | Poll |
| --- | ---: | ---: |
| Client and server on one CPU, no loops | 7.125 | 12.099 |
| Separate CPUs, no loops | 81.607 | 8.127 |
| Both loops on spare CPUs | 83.916 | 8.270 |
| One on the client CPU, one spare | 63.550 | 11.417 |
| One on the server CPU, one spare | 60.821 | 12.351 |
| One on each end | 12.051 | 16.931 |

[Plan](plan.md) · [pgbench starts](tables/starts.csv) · [Each direction](tables/boots.csv)

## How much came from moving both?

I subtracted the time with one loop at each end from the time with
two spare loops. Then I subtracted both individual savings. That's
the negative of `interaction` in [pairs.csv](tables/pairs.csv).

| Extra saving, µs | Pair 1 | Pair 2 | Pair 3 | Pair 4 |
| --- | ---: | ---: | ---: | ---: |
| Default | +30.122 | +27.851 | +26.801 | +28.845 |
| Poll | −1.787 | −2.284 | −1.185 | −0.474 |

Including pgbench startup, I got +28.316 and −1.500 µs on average.
Reversing the client and server CPUs kept the sign of the individual
savings in each boot. I used the prepared protocol, one connection
and 10,000 transactions per command.

The location of both ends mattered even without an index. Keeping
two CPUs busy can also change contention. I can't assign the extra
saving to a particular wakeup. For the actual lookup I used
[Workbench with four readers](../README.md).

## CPU time

I charged the entire lifetime of each loop, including startup and
exit. I used `wait4` after stopping the loop. Each child used
`SCHED_IDLE` on one CPU. I checked its affinity and policy before
and after pgbench.

| Two loops, CPU µs per transaction | Default | Poll |
| --- | ---: | ---: |
| Spare | 170.032 | 18.734 |
| Client | 96.304 | 18.641 |
| Server | 78.441 | 18.135 |
| Both | 11.558 | 15.347 |

The 768 loops used 171.04 guest CPU seconds at the default setting
and 34.01 with polling. I could account for 168.32 to 169.86 and
31.37 to 32.81 seconds inside the pgbench commands, respectively.
I used [the clock bounds](../clocks.md) including a 2 µs allowance
per child. Each lower bound was positive. This covers the two
processes only. It excludes CPU time spent polling in the kernel.

## Try it on Linux

Put [ends.py](ends.py) next to [pgbench.py](../../roundtrip/pgbench.py)
or use a full checkout. Use an ordinary account on a spare machine,
Python 3.10+ and a PostgreSQL bin directory. Pick four different
available CPUs. These commands create a temporary cluster and run
the six arrangements at your current idle setting.

```sh
python3 -I -B ends.py /path/to/pg/bin 0 1 2 3 --save ends.json
python3 -I -B ends.py --check ends.json
```

I used [the same guest and programs](../../hosts/portable/README.md)
as the Ubuntu generic kernel run. I checked two control boots first.
The eight measured boots had 576 pgbench starts and 5,760,000
transactions. To check the [records](samples) and rebuild the
tables offline, run these here in a full checkout.

```sh
python3 -B -m unittest -q
python3 -B check_ends.py
```
