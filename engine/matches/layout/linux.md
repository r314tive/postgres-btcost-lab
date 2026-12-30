# Run the two insert orders

Follow [the extra ZIP and Ubuntu controls](../linux.md#take-the-scripts-along)
through extraction of `btcost-linux` and the controls in `/tmp/bt/test`.
Keep `probe.py` beside `heap_order.py`. There's no need to run
the other index tests first.

In that directory, on the same boot, run

```sh
python3 -I -B heap_order.py /tmp/bt/g --checked /tmp/bt/test
```

This reuses the ten programs and six CPUs. It runs a control on both
layouts at 32 and 84 matches. For that control alone, choose a
different new directory and add `--stage gcheck`. The full run includes
`g1` through `g6`, 384 timed clusters and 94,371,840 calls outside
the control.

To stop between clusters, create `/tmp/bt/g/lab/pause`. Keep partial
records separately. Copy `/tmp/bt/g/samples` to a persistent disk.
For example, with a persistent home directory, make a new copy.

```sh
umask 077
mkdir "$HOME/bt-layouts" && cp -R /tmp/bt/g/samples "$HOME/bt-layouts/"
```

Review machine details, process IDs and timestamps before sharing.
The [original ZIP](../../hosts/save.md) covers a different run.

## Read the records

With the extra ZIP and the kit extracted as above, run these beside
`heap_order.py`. Change the sample path if you copied it elsewhere.
Use `py` on Windows and choose a new output directory.

```sh
python3 -I -B heap_order.py "$HOME/bt-layouts/samples/g6" --read
python3 -B check_heap.py --local "$HOME/bt-layouts/samples" --out layouts
```

In `estimates.csv` use `mix=packed` and `contrast=close-spread`.
For `measure=within`, positive means the two thresholds saved
more time on Close against the original statement. For
`measure=against_stock` the baseline is unmodified PostgreSQL.
Both count the decision. [The plan](plan.md) describes the two
layouts and the checks on the visible rows.
