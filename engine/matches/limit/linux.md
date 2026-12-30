# Run the two column lists

Use the [extra ZIP and the Ubuntu controls](../linux.md#take-the-scripts-along).
Extract the source kit too. Keep `probe.py` beside `analyze_column.py`
and `btcost-linux`. The controls in `/tmp/bt/test` and this run need
the same boot. There's no need to run the test at 16, 64 and 112
matches first.

From that directory, as the same ordinary user, run

```sh
python3 -I -B analyze_column.py /tmp/bt/j --checked /tmp/bt/test
```

This uses the six CPUs and programs from the controls. Both
indexes already exist at measurement time. On both copies I analyze
`tenant`, `code` and `pad`. On one I also analyze `ver`.

For just the control at 127 and 130 matches, use a separate new
directory and add `--stage jcheck`. The full command runs that control
and `j1` through `j6`. The six schedules have 768 clusters and
188,743,680 timed calls together.

Create `/tmp/bt/j/lab/pause` to stop between clusters. Keep partial
records separately. Save `/tmp/bt/j/samples` on a persistent disk.
For example, with a persistent home directory, make a new copy.

```sh
umask 077
mkdir "$HOME/bt-cutoffs" && cp -R /tmp/bt/j/samples "$HOME/bt-cutoffs/"
```

These records include machine details, process IDs and timestamps.
The application ZIP for the [original experiment](../../hosts/save.md)
doesn't include these samples.

## Check the records

Use a new output directory. With the extra ZIP and the kit unpacked
as above, run these beside `analyze_column.py`. I read the copy I plan
to keep. Change the sample path if you moved it elsewhere.

```sh
python3 -I -B analyze_column.py "$HOME/bt-cutoffs/samples/j6" --read
python3 -B check_limit.py --local "$HOME/bt-cutoffs/samples" --out cutoffs
```

In `predictions.csv`, `paid_reduction` is the time I saved by
including `ver`. It uses both live times, each with a charge for
one ANALYZE per 100,000 calls. `paid_saving` uses the change in
saving against the original statement on the same connection.
Positive favors including `ver` in both columns.

For a different number of calls, put [refresh.py](../refresh.py)
and [same.py](../same.py) from this revision beside the new `cutoffs`
directory. These two optional files are separate from the ZIP.

```sh
python3 -I -B refresh.py --tables cutoffs --out local-stats.html
python3 -B same.py --tables cutoffs --out local-stats.csv
```

Open the page locally. The CSV checks the [additional prediction](same.md)
at the original charge. Use `py` on Windows.
