# Run the mask test

I used the [revised order of the counter readings](../roundtrip/stopped.md).

Use a disposable Linux host with six available CPUs. The client
needs the [same process counters](../placement/protocol.md#count-movements)
as the placement test. Start in this directory with unused short paths.
Skip the first line if the [builds](../rules/README.md#run-it-again)
are available.

```sh
bash ../rules/replay.sh /path/to/postgres /path/to/postgres-experiment-workbench /tmp/bt-r --build-only
bash run.sh /tmp/bt-r /tmp/bt-m
python3 -B check_masks.py --lab /tmp/bt-m/lab --out /tmp/masks --details
```

I used `--controls` and then `--resume`. [masks.py](masks.py)
takes the [placement client](../placement/make_client.py) and
changes the allowed CPUs and the number of readers. For each of
the twelve settings every reader opens a new connection per mix
in the same cluster. The order changes by history and epoch.

[check_masks.py](check_masks.py) checks the clocks, masks and plans
and measures B on unmodified PostgreSQL. It also compares kpool
with kfixed on both statements. The optional `--details` table
gives the mean of four blocks per cluster, condition, mix and arm,
including the first and later readings separately.
