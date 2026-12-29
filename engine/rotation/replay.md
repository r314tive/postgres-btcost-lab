# Repeat the rotation

Use a disposable Linux host with six available CPUs, a private
writable directory and the [original build inputs](../rules/README.md#run-it-again).
The runs use local sockets, port 15633 and scheduler counters.

I reused the installations from the [width](../scaling/replay.md)
and [price](../price/replay.md) tests. The price controls alone
are enough to build and check the fourth server.

```sh
bash ../rules/replay.sh /path/to/postgres /path/to/postgres-experiment-workbench /tmp/bt-r --build-only
bash ../price/run.sh /tmp/bt-r /tmp/bt-q --controls
bash run.sh /tmp/bt-r /tmp/bt-q /tmp/bt-y
python3 -B check_rotate.py --lab /tmp/bt-y/lab --out /tmp/rotated --details
```

Skip the first two commands if you have those installations.
I ran [run.sh](run.sh) with `--controls` and then `--resume` on
the same output directory.

[rotation.py](rotation.py) generates the client from [price.c](../price/price.c)
and checks the [SQL hashes](inputs.json). [check_rotate.py](check_rotate.py)
checks all 64 positions, the counters, plans and timings. The optional
`--details` file gives each cluster's means of four blocks for each
combination of rotation, statement and mix.

## Read the comparisons

[rotate_stats.py](rotate_stats.py) uses the [same epoch weights](../scaling/reading.md).
`all` gives the mean over the four rotations inside a cluster. Rotation
0 is a fresh run of the previous order at four readers.

- `gross`, `cost` and `net` use the diagnostic build. These are A − C,
  T − C and A − T with T = (B + D) / 2.
- `control` and `duplicate` use kfixed and give T − C and B − D.
  `adjusted` subtracts the control from the diagnostic cost.
  `known_duplicate` is B − D on the diagnostic build.
- `within` uses A − T on kfixed. `against_pool` and `against_stock`
  compare T on kfixed with T on kpool and unmodified PostgreSQL.
  `storage` compares T on unmodified PostgreSQL with T on kpool.
- `D` in the mix column means the difference Packed minus Even.
  The arm named D always means the second run of the live decision
  on a build that can choose.

For [the position check](positions.md) I compare rotations 0 and 2 in `positions.csv`.
Columns `e1` to `e6` give the six runs for each comparison.
I use the same positions and number of blocks in both pairings.

All times are µs per completed call. `elapsed` uses the parent timer.
`backend` and `queue` sum CPU and runnable queue time on the four
backends. `gap` is the last finish minus the mean finish.
