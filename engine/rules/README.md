# Do I need the confidence table?

I tried two thresholds. Read the first batch from the unique index on
`code`. At 384 entries or more, try `(tenant, ver)`. Keep it if it
returns 1 to 128 entries in a single batch.

I compared this with the [table](../confidence/model.h) fitted on 81
histories. I kept the [batch allocator](../confidence/allocation.md),
the statistics check, the probe limit and the hints the same.

I timed 30 new histories after warm-up. Then I rebuilt the five servers
and ran the same queries in the same order.

| Key 7, autocommit, µs per call | [First run](results.md) | [Repeat](repeat/results.md) |
| --- | ---: | ---: |
| PostgreSQL | 108.23 | 103.00 |
| Batch reuse alone | 107.65 | 102.44 |
| Two thresholds | 104.56 | 99.64 |
| Confidence table | 105.63 | 101.23 |
| Fitted time estimate | 104.88 | 99.98 |

The table took 1.02% and 1.60% longer than the two thresholds.
I had set the cutoff at 1%. In the first run one of the three
pairs of orders gave a small difference in the other direction.

The thresholds were at least 5% slower than PostgreSQL on one history
in the first run and two in the repeat. With the table I saw no such
loss in either run.

In s24 the table kept the original scan. Against the two thresholds
it saved 7.15 µs in the [first run](tables/primary.csv) and 4.16 µs
in the [repeat](repeat/tables/primary.csv). In s43 it made the same
choice and lost 8.51 and 6.72 µs. I checked the path before timing.

[Change the mix offline](compare.html) · [Protocol](protocol.md) · [Inputs](inputs.json)

## What did I pay for?

I used a local client. The timer includes the decision, any work on the
other index, getting the row back and checking all four fields. With an
existing plan it excludes preparation. I also [timed new connections](results.md#a-new-connection).

The [training run and fit](../confidence/tables/training-cost.json) took
357.12 s. Against unmodified PostgreSQL the table would need about
138 million calls on key 7 to cover that cost at the first rate and
203 million at the second. It never caught up with the two thresholds
at either rate. I chose those thresholds after earlier experiments.
I didn't price that work.

[Which plans qualify?](../confidence/rule.md) · [Time by history](tables/warm-cases.csv) · [Training cost](tables/payback.csv) · [Repeat](repeat/tables/payback.csv)

## Check the numbers

Run these in this directory with Python 3.10 or later. They use the
standard library. I kept the [first archive](runs.tar.gz) and the
[repeat](repeat/runs.tar.gz) separate. The same SQL, seeds and order
apply to both.

I lost most of an intervening run when the host restarted. Only
117 records survived. I excluded those and ran all 1,148 jobs again.
During the repeat I copied completed records out of the VM as it ran.

```sh
python3 -B verify.py
python3 -B -m unittest -q
python3 -B page.py --verify
```

I also ran `node check_compare.js` to check the offline page against the CSV files.

[records.py](records.py) checks the workload, plan, build and result.
[measure.py](measure.py) compares the timings. [mixcheck.py](mixcheck.py)
lets the local key frequencies vary at a fixed overall share.

## Run it again

I used [PostgreSQL](https://github.com/postgres/postgres/tree/9a96fa1fb5bb237355a81ae9580365c4193bb0fe)
and [Experiment Workbench](https://github.com/r314tive/postgres-experiment-workbench/tree/165b9eded991c9604c072c9f0d8580ec822b023e)
on [Alpine Linux x86-64](platform.txt) with six virtual CPUs. PostgreSQL used
8 KiB pages and 256 MiB of shared buffers. The [second build](repeat/platform.txt)
used a different installation directory and the same [settings](../trial.py).

Use clean checkouts on a disposable Linux host with the
[build tools](../README.md#fresh-linux-replay), downloaded Go modules,
a non-root user and free port 15633. Pick a short new absolute path.
The SQL creates tables, holds transactions open and installs extensions.

```sh
bash replay.sh /path/to/postgres /path/to/postgres-experiment-workbench /tmp/bt-rerun
```

This builds five servers and starts a fresh cluster for each of the
1,148 jobs. It saves the analysis in `/tmp/bt-rerun/analysis`.
To build the servers for the multi-reader tests and stop there, add
`--build-only` as the last argument.
[patches.py](patches.py) checks that the three selectors differ only in
the rule. The patches assume one lab query.

[Earlier experiment](../confidence/README.md) · [Four readers](../readers/README.md) · [PostgreSQL copyright](../../COPYRIGHT.postgresql)
