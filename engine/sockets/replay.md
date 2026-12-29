# Run the four connections again

Use the same [disposable Linux setup](../scaling/replay.md) with
six available CPUs. Start in this directory with unused short paths.
Skip the build if you have it.

```sh
bash ../rules/replay.sh /path/to/postgres /path/to/postgres-experiment-workbench /tmp/bt-r --build-only
bash check_loop.sh
python3 -B -m unittest -q
bash run.sh /tmp/bt-r /tmp/bt-z --controls
bash run.sh /tmp/bt-r /tmp/bt-z --resume
python3 -B check_sockets.py --lab /tmp/bt-z/lab --out /tmp/clients --details
```

[check_loop.sh](check_loop.sh) tries the [client loop](poll.c) with
a [stand-in for libpq](test_poll.c). It delivers replies in reverse
order and splits the row from the end of the result. It also checks
that cancellation, a lost connection and a wrong row stop the run.

[sockets.py](sockets.py) uses the [same client](../scaling/scale.c)
for the barrier, the counters, the warmed sessions and the blocking
case. With j client processes, client i serves the connections
whose number modulo j equals i. Numbers start at zero. Each worker
checks the four returned fields before issuing the next request.
It keeps the two mixes on separate sessions. Only four backends
run lookups in any block.

## What did I count?

Each trace gives the count on key 7, start and finish in ns from
release, backend PID, client CPU time, wait to run and time slices,
then the same three backend counters. Both time counters are in ns.
The last three entries count requests sent, replies received and
calls to `poll` that returned at least one event.

The first j traces carry the figures for the
j clients. The other traces have zeros for client counters and
polls. Backend counters occur once per connection.

[check_sockets.py](check_sockets.py) checks the plans on key 7
against the [earlier observations](../scaling/tables/paths.csv)
for each timed history. It checks all four clocks, the count of
generic plans and each setting in [the schedule](inputs.json).
The optional `clusters.csv` keeps the means over four blocks
per setting, mix and statement, including the controls.

- In `rates.csv`, `elapsed` includes waiting for the slowest reply.
  Time columns are in µs per completed call. `polls` and `slices`
  are counts per completed call. `queue` is the sum of waiting to
  run across the clients and backends. It can overlap elapsed time.
- `stock.csv` averages the two mixes on unmodified PostgreSQL.
  `savings.csv` holds the client fixed. `combined.csv` starts from
  four blocking clients on unmodified PostgreSQL. All three use B.
- `interactions.csv` gives the difference in savings between mixes
  and the mean absolute disagreement g between orders. The four
  comparisons use B across builds, A across builds, A minus B on
  unmodified PostgreSQL and B minus A across builds. The two
  builds are kpool and kfixed.
- `changes.csv` compares each setting with four polling clients on
  the same CPUs. For the four comparisons it gives the change in
  g. Negative means less disagreement. Columns `e1` to `e6` give
  the individual runs behind the [intervals](../scaling/reading.md).
