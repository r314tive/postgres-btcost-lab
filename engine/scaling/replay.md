# Run it again

I used [six virtual CPUs on one Linux guest](host.md). The
[server builds](../rules/README.md#run-it-again) take a clean
PostgreSQL checkout, a clean Workbench checkout at the stated commit
and the Go modules in the local cache. Use an unprivileged user on
a disposable machine. The test starts its own clusters on port 15633.

Allow six CPUs, local Unix sockets, access to `/proc/PID/schedstat`
and the ability to set affinity for the client's own processes,
including the PostgreSQL backends. Pick two short, unused paths.
From this directory run

```sh
bash ../rules/replay.sh /path/to/postgres /path/to/postgres-experiment-workbench /tmp/bt-r --build-only
bash run.sh /tmp/bt-r /tmp/bt-w
```

If the five servers are already built, use just the second command.
I ran the two parts of that command separately.

```sh
bash run.sh /tmp/bt-r /tmp/bt-w --controls
bash run.sh /tmp/bt-r /tmp/bt-w --resume
```

`--controls` records [26 clusters](runs/checks.tar.gz) on s24 and s43. `--resume` checks
the build, reads back completed records, checks the controls and
continues the queue. Each receipt lives under `/tmp/bt-w/lab/results`.
The SQL and run order come from [study.py](study.py).

[launch.py](launch.py) runs width, placement and connection startup
in that order in each of six epochs. The first epoch is w1, p1, s1.
The second is w2, p2, s2. Each stage finishes with a check of its
records before the next stage can start. To check a stage again use

```sh
python3 -B verify.py --lab /tmp/bt-w/lab --stage w1
```

The [client](scale.c) forks before opening connections. The parent
takes the elapsed time across the release and the last reply.
`application_name` opts in to a lab patch. The patches assume one
query on two indexes. [verify.py](verify.py) checks plans for key 7
before timing warmed statements. The client also checks the prepared
statement counters and the data in every result. The startup test
uses fresh connections without running EXPLAIN on them.

When all 21 stages finish, choose a new directory for the results.

```sh
python3 -B rebuild.py --lab /tmp/bt-w/lab --out /tmp/bt-results --details
```

[rebuild.py](rebuild.py) writes the SQL and receipts in seven archives,
unpacks them and checks the schedules again. [contrasts.py](contrasts.py)
writes the tables. `--details` adds one row per cluster, reader count,
placement, mix and statement. The rates in this file are means of four
blocks. The [calculation notes](reading.md) describe the differences.

To check the saved tables, figures and page, use Python 3.10 or later.

```sh
python3 -B -m unittest -q
python3 -B rebuild.py
python3 -B plot.py
python3 -B pairs.py
python3 -B viewer.py
```

[predict.py](predict.py) reads w1 to w3 in this checkout. For a fresh
run [score.py](score.py) still compares against the [saved
predictions](prediction.csv). None of these calculations runs in
the server.

[Protocol](protocol.md) · [Calculations](reading.md) · [Earlier four-reader test](../readers/README.md)
