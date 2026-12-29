# Which connection got key 7?

Four readers made 240 calls each. I kept 240 of the 960 calls on key 7
and changed who made them. The other 720 calls were on key 8.

I tried the [two thresholds](../rules/README.md) against the original
plan. Both builds reuse memory for the B-tree batch. I timed the block
until the last reply and divided by 960.

| Time saved, µs per completed call | [First run](results.md) | [Repeat](repeat/results.md) |
| --- | ---: | ---: |
| 60 calls on key 7 per reader | −0.103 | −0.571 |
| All 240 on one reader | +0.816 | −0.229 |
| Difference | +0.920 | +0.342 |
| Paired 95% interval for the difference | +0.247 to +1.599 | −0.214 to +0.952 |

I expected the thresholds to help more when one reader had all 240
calls. The first run supported that. In the repeat the thresholds
lost time both ways and the interval included zero. I'd leave this open.

I also [subtracted the control time](control.md) inside each cluster.
That gave +0.487 and +0.481 µs. Both intervals included zero.

[Protocol](protocol.md) · [Repeat](repeat/protocol.md) · [Inputs](inputs.json) · [Client](readers.c)

[Where did the saving go?](../scaling/finish.md) · [One to twelve readers](../scaling/README.md)

## Check the numbers

Run these in this directory with Python 3.10 or later.

```sh
python3 -B check.py
python3 -B control.py --verify
python3 -B -m unittest -q
```

The [first archive](runs.tar.gz) and [second archive](repeat/runs.tar.gz)
contain the SQL and Workbench records. The checks cover the work per
reader, the plans, the returned rows and the order of the blocks.

In [blocks.csv](tables/blocks.csv) and [the repeat](repeat/tables/blocks.csv),
`paths` records the four plans for key 7 on statement B before timing.
I didn't trace individual calls. The times include the decision,
checking every reply and waiting for the slowest reader. Connection
setup and preparation are outside the timer.

## Run it again

I used the [same five servers](../rules/repeat/platform.txt) for both
runs. On a disposable Linux host, keep the installation from
[the single reader test](../rules/README.md#run-it-again).
From this directory, choose a new output directory for each run.

```sh
bash run.sh /tmp/bt-rerun /tmp/bt-readers
bash run.sh /tmp/bt-rerun /tmp/bt-readers-repeat
```

Each run checks two earlier examples on ten clusters before timing
twelve new histories on 360 clusters. [check.py](check.py) saves
the analysis alongside the Workbench records.
