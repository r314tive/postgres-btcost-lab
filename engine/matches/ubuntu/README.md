# Taking the three tests to Ubuntu

I used the [same application](../../hosts/ready/one.md) and
[eight files](../linux.md#take-the-scripts-along) on Ubuntu 24.04.5,
with six of twelve virtual CPUs. I ran each experiment on a fresh
boot. This is still a guest on the same host.

The [pilot](pilot) has only the control for the two column lists.
The reader rejected it as a complete run. The rows below each have
six schedules. The counts exclude the controls.

| Test | Timed clusters | Measured calls |
| --- | ---: | ---: |
| [16, 64 or 112 matches](entries/tables/predictions.csv) | 288 | 70,778,880 |

With the same connection, going from 16 to 112 matches cost
1.354 µs in saving after 473 updates and 1.555 after 715.
Both falls were smaller than the [prediction](../plan.md).
I kept all six schedules in each comparison.

I checked the receipts and rebuilt the tables on Windows. The
CSV files matched the ones I made in the guest. The decision
and any discarded work count in the live times.

From `engine/matches` in a clean checkout, run

```sh
python3 -I -B analyze_column.py ubuntu/pilot/samples/jcheck --read
python3 -B check_matches.py --local ubuntu/entries/samples --out entries-local
```

## The two column lists

I also kept the [control and first three schedules](cutoffs/samples)
as each finished. These cover 94,371,840 timed calls. I haven't
calculated any estimates for this part. Check each separately with

```sh
set -e
for i in jcheck j1 j2 j3
do
  python3 -I -B analyze_column.py "ubuntu/cutoffs/samples/$i" --read
done
```
