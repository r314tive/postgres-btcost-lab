# Should I look at the other index?

PostgreSQL has already opened the unique index on `code`. I can count
the TIDs in its first batch. Would I pay to check `(tenant, ver)` too?

I tried a small [table](model.json) fitted on 81 update histories. If
the evidence is weak, I keep the original scan. Doing that after opening
the second index still costs time.

I also changed how PostgreSQL allocates a B-tree batch. Here is why
I measured that change separately.

| Warmed calls on key 7 | PostgreSQL | Storage alone | Storage and selection |
| --- | ---: | ---: | ---: |
| Autocommit, µs | 123.44 | 121.49 | 114.65 |
| Pipeline of 120, µs per call | 31.48 | 30.58 | 20.49 |

On these 12 histories selection alone **lost 4.7%** in autocommit.
With the same batch storage on both sides it saved 5.6%. A pipeline
entry is the time for the transaction divided by 120. It says little
about how long a single request waits.

[Results](results.md) · [Change the mix offline](explorer.html) · [Try simpler rules](../rules/README.md)

## Check the numbers

In this directory with Python 3.10 or later and its standard library,
choose a fresh output directory.

```sh
python3 -B -m unittest -q
python3 -B regenerate.py
python3 -B verify.py checked
python3 -B report.py checked checked/results.md
python3 -B explorer.py checked checked/explorer.html
```

On Windows use `py -X utf8` in place of `python3`. No database is
needed. [regenerate.py](regenerate.py) checks 612 SQL files, including
repeats of 381 distinct bodies. [verify.py](verify.py) reads the
[archive](runs.tar.gz), checks schedules, SQL, plans and hashes,
refits the table and compares it with [model.h](model.h). Diagnostic
runs stay separate.

I used Python 3.10 for the original fit. On newer versions,
[replay_math.py](replay_math.py) adds the same numbers in the same
order so I can check both fits and the CSV files exactly.

Optionally run `node check_explorer.js`. It checks the four builds against
deployment.csv, short connections and the interactive controls offline.
I used Node.js 24.

## Notes

- [Design](design.md), [score](protocol.md) and [execution](rule.md)
- [What the next batch tells us](decision.md) and [the fitted time estimate](linear.json)
- [Client tests](extended.md), [allocation](allocation.md) and [file guide](files.md)
- [Earlier experiments](continuity.md) and [related work](references.md)

## Run it again

I used [PostgreSQL](https://github.com/postgres/postgres/tree/9a96fa1fb5bb237355a81ae9580365c4193bb0fe)
and unmodified [Workbench](https://github.com/r314tive/postgres-experiment-workbench/tree/165b9eded991c9604c072c9f0d8580ec822b023e).
Apply [patches](patches/) separately to clean source. These prototypes
assume one lab SELECT. The SQL installs extensions, changes tables and
prepares transactions. Use a disposable Linux x86-64 host with the
[build prerequisites](../README.md#fresh-linux-replay), clean local
checkouts, downloaded Go modules, an unprivileged user and free port
15633.

```sh
bash replay.sh /path/to/postgres /path/to/postgres-experiment-workbench /tmp/bt-exclusive
```

The replay uses the saved model and prebuilt patches for the capped
variants. Retraining elsewhere can change decisions. I ran each stage
separately. The combined wrapper has not had a fresh end-to-end run.

[PostgreSQL copyright](../../COPYRIGHT.postgresql)
