# Does it carry over to pgbench?

Only in part. With the [lookup client](README.md) I saved a
little time on six CPUs by giving each process two connections.
I lost time on four CPUs. With pgbench I got the loss on four
CPUs again. The saving on six didn't hold up.

I used one pgbench process, four connections and a single
prepared `SELECT 1`. Two threads had two connections each.
With four threads each had one. I used the same six guest
CPUs as PostgreSQL or limited both programs to the same four.

## 240 calls per connection

These are µs per completed call. I divided a million by the TPS
in each report. A negative difference means two threads finished
sooner. The last column is the difference when I timed the
whole command, including startup, connection and exit.

| Setup | CPUs | Two | Four | Two minus four | 95% interval | Including startup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Workbench | 6 | 22.488 | 22.686 | −0.198 | −1.390 to +0.760 | +0.417 |
| Workbench | 4 | 21.290 | 16.106 | +5.184 | +2.930 to +7.453 | +6.066 |
| Empty | 6 | 22.629 | 17.286 | +5.343 | +3.966 to +7.053 | +6.089 |
| Empty | 4 | 19.130 | 4.083 | +15.046 | +12.102 to +18.180 | +15.812 |

On six CPUs in Workbench I got the sign I expected in three of
six runs. Including startup changed the mean from −0.198 to
+0.417 µs. On the empty cluster two threads took longer in
all six runs. Both setups gave a loss on four CPUs in every run.

## 10,000 calls per connection

| Setup | CPUs | Two | Four | Two minus four | 95% interval | Including startup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Workbench | 6 | 21.938 | 20.652 | +1.286 | +0.864 to +1.640 | +1.302 |
| Workbench | 4 | 23.224 | 19.417 | +3.807 | +2.128 to +5.895 | +3.825 |
| Empty | 6 | 21.263 | 18.662 | +2.601 | +2.070 to +3.238 | +2.616 |
| Empty | 4 | 22.777 | 17.856 | +4.921 | +4.325 to +5.409 | +4.936 |

Two threads took longer in all six runs in every row, on both
clocks. The extra time was greater on four CPUs than on six
by 2.521 µs in Workbench and 2.320 on an empty cluster, using
the pgbench reports.

One thing I hadn't expected was 4.083 µs on four CPUs in the
short test and 17.856 in the long one with four threads on an
empty cluster. I checked the allowed CPUs. I didn't record which
CPU ran each thread during the command. The two setups also have
different server settings.

Each cluster ran each combination twice, once in each order.
I averaged the two readings, subtracted inside each run and
[resampled six runs](../scaling/reading.md). I rotated which
four CPUs were available. Each CPU was in four of the six sets.
I used separate empty clusters and [Workbench](../README.md#what-ran)
clusters with the s24 setup. The query never touched the table.
I didn't time cluster setup.

I kept all 192 reports from the 24 timed clusters. All 3,932,160
calls completed. There were no failed transactions. I left out
the [two preliminary clusters](threads-pilot.json) and a separate
check of the one-file command. On Alpine I got the same
[locale warning](../roundtrip/pgbench.md) on the empty clusters.

[What I expected](threads-plan.md) · [Reports](threads.json) · [Times and intervals](threads.csv) · [One connection](../roundtrip/pgbench.md)

## Try it with one file

I ran [threads.py](threads.py) in a directory with just that file.
This runs the empty clusters. It needs Python 3.10 or later, an
unprivileged Linux account, six available CPUs and a PostgreSQL
installation with pgbench. It starts temporary servers with
local sockets.

```sh
python3 -B threads.py "$(pg_config --bindir)" --save example.json
python3 -B threads.py --check example.json
```

## With Workbench

To check the saved records offline from this directory, run
`python3 -B check_threads.py`. To repeat both setups, keep the
[installation](replay.md) in `/tmp/bt-r`. Use new paths for
the controls and the timed run.

```sh
python3 -B check_threads.py --run /tmp/bt-r /tmp/bt-pilot --pilot
python3 -B check_threads.py --run /tmp/bt-r /tmp/bt-threads
python3 -B check_threads.py --file /tmp/bt-threads/threads.json --out /tmp/threads.csv
```
