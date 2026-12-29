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

## Read the two orders

I added this check [after the first two runs](order.md).
In `orders.csv` each row uses the same batch allocator on both
sides. `d_one` and `d_eight` give the signed change in saving at
each window. `one` and `eight` give the mean absolute difference
in that change between the two orders. `change` is eight minus one.
A negative number means the two orders agreed more closely at eight.

For `adjusted` I subtract the change on Result from that on the
lookup before taking absolute differences. `adjustment_one` compares
the resulting disagreement with that for the lookup alone at one,
and `adjustment_eight` does the same at eight. Rows 1-2 and 3-6 give
means over the stated runs.
