# Reproduce the placement test

I used the [same guest](../scaling/host.md) and four of the original
[server builds](../rules/README.md#run-it-again). Pick a short new
directory. Use an unprivileged user on a disposable Linux host with
six available CPUs. The client also reads `/proc/PID/sched`,
`/proc/PID/stat` and `/proc/PID/schedstat`.

From this directory, skip the first command if you already have
the installations from the reader test.

```sh
bash ../rules/replay.sh /path/to/postgres /path/to/postgres-experiment-workbench /tmp/bt-r --build-only
bash run.sh /tmp/bt-r /tmp/bt-t
python3 -B check_place.py --lab /tmp/bt-t/lab --out /tmp/placed --details
```

I ran `run.sh` first with `--controls` and then with `--resume` on
the same output directory. Both routes run the checks on s24 and s43
before the six timed epochs.

[make_client.py](make_client.py) starts from the [width client](../scaling/scale.c).
[location.c](location.c) changes the CPU masks and adds two readings
around each block. The client still uses the same prepared statements,
keys, reply checks and clock. The parent records each worker's start,
finish, CPU times, time waiting to run, time slices, migrations and
the CPU numbers on both sides of the socket.

[check_place.py](check_place.py) checks the observations against the
[planned order](positions.py). [placement_stats.py](placement_stats.py)
compares conditions in the same Workbench clusters. The optional
`clusters.csv` file keeps the means over four blocks. The complete
block records are in the [archive](runs.tar.gz). The [server hashes](tables/binaries.json)
match the earlier builds. The [client hash](../scaling/host.md)
is from the original run.

[at_release.py](at_release.py) reads the CPU numbers observed before
release. The additional columns for this check and for the [two
sides](sides.md) come from the same blocks. I added both calculations
during the run. After t3 I also counted how often the reader with
all 240 calls on key 7 finished last in Half. A tie gives each last
finisher equal credit in these counts. After t4 I compared the
changes in saving between the three fixed layouts, matching the
epochs before taking the interval. I made no change to the client
or its schedule.
