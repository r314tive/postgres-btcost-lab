# How long does SELECT 1 take?

I used one pgbench client on the same guest CPU as PostgreSQL
and on a different CPU. I ran a single prepared statement.

```sql
SELECT 1;
```

| µs per completed call | Same CPU | Other CPU | Extra |
| --- | ---: | ---: | ---: |
| Empty cluster | 7.61 | 84.21 | +76.60 |
| Workbench | 7.38 | 82.47 | +75.09 |
| Empty cluster, including startup | 7.95 | 84.66 | +76.71 |
| Workbench, including startup | 7.72 | 82.91 | +75.19 |

The first two rows use a million divided by the TPS in each report.
For the last two I timed the whole pgbench command, including CPU
selection, connection and exit. I kept cluster setup outside the clock.

## Try it with one file

I ran [pgbench.py](pgbench.py) from a directory containing just
that file. This starts its own PostgreSQL in a temporary directory.
It needs two allowed Linux CPUs, a non-root user, Python 3.10 or
later and a PostgreSQL installation with pgbench.

```sh
python3 -B pgbench.py "$(pg_config --bindir)" --save example.json
python3 -B pgbench.py --check example.json
```

I ran pgbench over a Unix socket. For each server CPU I ran four
sets of 10,000 calls on that CPU and four on the other CPU, in
[interleaved order](pgbench-plan.md). I put the server on the other
CPU and repeated the comparison. I checked the postmaster's CPU
mask before each invocation.

I used three pairs of vCPUs on [one guest](../scaling/host.md).
I tried both an empty cluster and the [Workbench](../README.md#what-ran)
setup with the table and writer still present. The query didn't
read the table.

## All six directions

I subtracted time on the same CPU from time on the other CPU,
in µs per completed call, before rounding.

| Server CPU | Other CPU | Empty cluster | Workbench |
| ---: | ---: | ---: | ---: |
| 0 | 1 | +77.67 | +74.10 |
| 1 | 0 | +75.64 | +75.85 |
| 2 | 3 | +76.55 | +73.21 |
| 3 | 2 | +75.30 | +75.49 |
| 4 | 5 | +79.53 | +73.35 |
| 5 | 4 | +74.90 | +78.52 |

I saw the difference in all twelve comparisons. I used the same
unmodified PostgreSQL 20devel binary throughout. All 96 invocations
finished their 10,000 calls without a failed transaction. On Alpine,
initdb warned that it couldn't find system locales. I used
`--no-locale` and `LC_ALL=C` for the empty clusters.

This is one QEMU guest with WHPX. I don't know how much of the
difference would survive on a dedicated Linux machine. There was
no index choice in this measurement.

To check all the [saved reports](pgbench_runs.json) offline,
run `python3 -B bench_run.py` from this directory. The preliminary
one-file run on the first pair is outside these numbers.

## With the Ubuntu packages

I also tried the standalone script with PostgreSQL and pgbench
16.16 from Ubuntu 24.04.5. I limited it to guest CPUs 3 and 7.
Moving the client to the other CPU added 60.80 and 60.65 µs per
call in the two directions. All 160,000 calls completed. I kept
this check separate from the six directions above.

I used Ubuntu user space on Linux 6.12.115-0-virt in a fresh
eight-vCPU WHPX guest. No Workbench or index rule ran in this
check. To read [the output](example16.json) offline, run
`python3 -B pgbench.py --check example16.json`.

[Plan and commands](pgbench-plan.md) · [Four connections with pgbench](../sockets/threads.md) · [Sending eight requests](README.md) · [Moving two backends](../placement/README.md)
