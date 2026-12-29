# Run the window test

Use the [same five builds](../rules/README.md#run-it-again) on a
disposable Linux machine. Give the client six CPUs and access to
the [same process counters](../placement/protocol.md#count-movements)
as in the placement test. Choose short new paths. From this directory
skip the first line if those builds are available.

```sh
bash ../rules/replay.sh /path/to/postgres /path/to/postgres-experiment-workbench /tmp/bt-r --build-only
bash run.sh /tmp/bt-r /tmp/bt-x
python3 -B check_turns.py --lab /tmp/bt-x/lab --out /tmp/turns --details
```

I [stopped the first run](stopped.md) and kept it separate.
For the repeat I used `--controls` and then `--resume` on the same output directory.
[turns.py](turns.py) checks the workload against [inputs.json](inputs.json).
[make_turns.py](make_turns.py) adds [the two windows](pipeline.c) to
the placement client. Both statements have the same column labels
and return the same four values in text format.

The client uses a blocking local connection with a fixed maximum of
eight small requests. It calls `PQsendPipelineSync` for every lookup
and `PQflush` once per group. It checks every result, including one
`PGRES_PIPELINE_SYNC` per call. The timer includes entering and
leaving pipeline mode. This loop assumes the tiny known sizes of
these requests and replies. See [libpq's notes on interleaving
reads and writes](https://www.postgresql.org/docs/19/libpq-pipeline-mode.html)
for general use.

[check_turns.py](check_turns.py) checks the records and calls
[turn_stats.py](turn_stats.py). The optional `--details` file gives
means over four blocks per cluster, statement, window, mix and
reader setting.
