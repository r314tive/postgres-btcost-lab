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

In `spread.csv` I use all four blocks and compare the two orders
within each history. The first and second columns of times are the
mean absolute disagreements before and after adding a reader.
`other_change` repeats the increment with two more CPUs available.
`difference` subtracts this from the first change in each run, as
in [the additional prediction](spread.md). The last comparison
would need eight CPUs. I left those fields empty.

In `same.csv` I use A minus B in each mix, on unmodified PostgreSQL
alone. Columns `d1` to `d6` give the signed difference between the
two mixes in each run, Packed minus Even. Columns `g1` to `g6` give
the mean absolute disagreement between orders as above. `next_five`
averages `g2` through `g6` for the [check after m1](spread.md#after-m1).

I added `adjusted.csv` after m6. I subtract the time for A from
that for B inside each cluster and mix. I compare kpool with
kfixed on this difference, as in the [width test](../scaling/reading.md).
The clock on B already includes the choice. This subtraction checks
sensitivity to differences on the original scan.
