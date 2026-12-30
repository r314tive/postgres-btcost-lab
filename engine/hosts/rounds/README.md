# Keep each finished schedule

The [one-file run](../ready/one.md) writes a ZIP after six schedules.
If `/tmp` is cleared on reboot, I can lose the earlier ones too.
I use [rounds.py](rounds.py) to keep a second copy as I go.

## On Linux

Use the [same setup](../ready/README.md) with an ordinary account.
Put the two files in a private directory. Choose a **new folder**
on a persistent Linux filesystem that supports directory fsync.
In Bash, for a known direct Linux boot and a persistent home directory,

```bash
set -o pipefail
python3 -I -B btcost-ubuntu.pyz --kind direct --save "$HOME/run.zip" |
  python3 -I -B rounds.py "$HOME/run-samples"
```

Choose `guest`, `container` or `unknown` when appropriate. Keep
the pipe on standard output. The first command still makes the ZIP.
The second echoes the log and copies the files each time the runner
reports a saved schedule. It also works with `--finish`. In that case
it copies the existing control with the first completed schedule.

The copy runs in a separate process. It can overlap the next schedule.
Use the same arrangement on both sides of a comparison. The records
include machine details, process IDs and timestamps. Nothing is uploaded.

## After a stop

```sh
python3 -I -B rounds.py --check "$HOME/run-samples"
```

This checks the file lists and hashes and prints the SHA-256 of
each `files.json`. It returns an error on a partial run. Keep those
schedules separately. Start a new series in a fresh directory.
Don't fill a gap with data from another run.

With all seven folders present, I can recover the ZIP even if
the first process didn't reach the last step. On either machine,
with Python 3.10+ and the same application, run

```sh
python3 -I -B btcost-ubuntu.pyz --from-samples "$HOME/run-samples" --save "$HOME/recovered.zip"
python3 -I -B btcost-ubuntu.pyz --check "$HOME/recovered.zip"
```

On Windows use `py` and the paths to the saved files. These commands
run the experiment reader and check the queries, replies and estimates.
A file hash alone only checks the copy.

## Extra tests

For the optional [count](../../matches/linux.md),
[column list](../../matches/limit/linux.md) or
[insert order](../../matches/layout/linux.md) tests, use the standard
working directories below. Complete the application controls first.
Keep `-u` on the first command so the output arrives as each stage finishes.

```bash
set -o pipefail
python3 -u -I -B probe.py /tmp/bt/v --checked /tmp/bt/test |
  python3 -I -B rounds.py --study entries "$HOME/counts"
python3 -I -B rounds.py --study entries --check "$HOME/counts"
python3 -B check_matches.py --local "$HOME/counts" --out count-tables
```

| Runner | Work directory | Study | Reader |
| --- | --- | --- | --- |
| `probe.py` | `/tmp/bt/v` | `entries` | `check_matches.py` |
| `analyze_column.py` | `/tmp/bt/j` | `cutoffs` | `check_limit.py` |
| `heap_order.py` | `/tmp/bt/g` | `layouts` | `check_heap.py` |

Use a different destination each time. The saved directory is the
input for the corresponding reader. Each test has its own control
and six schedules.

## A stopped guest

I tried this on Ubuntu 24.04.5 in QEMU with a separate ext4
volume. I stopped my test guest from Windows once the control
had been copied and the first timed schedule had started.

I mounted a copy of the volume in another guest. The
[control](interrupted/check) was byte for byte the same as a
copy I had taken out of the first guest before stopping it.
Both readers refused to count this as a full run.

Before I stopped the guest, I also replayed the save messages for
an [earlier run](../portable/generic) with all six schedules. I
used its seven directories on the same volume. After the stop
I recovered that ZIP. Its SHA-256 matched the original one.

```text
5362d1dc6591d8059d597218df5e6a60b0c99b14e40c20d7ec08a029a5670a07
```

This tests losing the guest. The host and its disk stayed on.
From the repository root, check the control and earlier records with

```sh
python3 -B engine/hosts/readback.py engine/hosts/rounds/interrupted/check
python3 -I -B engine/hosts/rounds/rounds.py --check engine/hosts/portable/generic
```

## Saving during a full run

I ran a new [series](complete) on Ubuntu 24.04.5 in QEMU. I used
six of twelve guest CPUs (0, 2, 4, 6, 8 and 10) and 4 GiB of RAM.
I copied the control and each of the six schedules to an ext4
volume. I also sent each copy out over a separate serial port.
I checked the [first half](https://github.com/r314tive/postgres-btcost-lab/tree/c0bf96ea8601772f9cd151817e57c8be33548aa1/engine/hosts/rounds/complete)
while the second half was running.

I let this run finish. I booted another guest with a copy of the
volume, the same application and no `/tmp/bt`. The [seven file
lists](receipt.json) matched. I rebuilt the ZIP on Ubuntu and
again on Windows. Both matched all 25,457,541 bytes of the
original.

```text
dc39f00f62b83e7dede7c9494b963e7e78d177096007175b94c68ffa2ff7d23c
```

The run took 6,423 s including controls and saving the result.
Recreating the ZIP took 8.423 s in the second guest. Checking it
took 7.757 s. This run doesn't isolate the cost of making copies.

### From the repository

With Python 3.10+ and a full checkout, run these from the root.
The output name must be new.

```sh
python3 -I -B engine/hosts/rounds/check_copy.py --save recovered.zip
python3 -I -B engine/hosts/rounds/check_copy.py --earlier
```

[The reader](check_copy.py) checks the workload records, rebuilds
the tables and compares the SHA-256 of the entire ZIP. It works
without the application, a server or a network. Omit `--save` to
check without keeping the ZIP. Use `--earlier` for the older
complete run from the interruption test.

### What was in the recovered ZIP?

The six schedules covered 1,152 Workbench clusters and 212,336,640
calls. I left out the control. I used four readers on six shared
guest CPUs. On Packed, one reader handled all 240 calls on code 7.
On Even each got 60. I divided the time to the last reply by 960.
Times are µs per completed call. The [intervals](../reading.md#one-setting)
use whole schedules.

| | PostgreSQL | Live | Saved | 95% interval | Positive |
| --- | ---: | ---: | ---: | ---: | ---: |
| Packed | 23.343 | 23.099 | +0.244 | +0.193 to +0.299 | 6/6 |
| Even | 20.825 | 20.969 | −0.144 | −0.206 to −0.082 | 0/6 |

Live includes the choice. In the [separate replay test](../costs.md)
on Packed I saved 0.766 µs with a recorded answer and paid
0.492 µs to choose, leaving 0.274 µs on that build.
Open `tables/local.html` in the extracted ZIP to see both comparisons.

The [fitted rule](../../confidence/README.md) saved 0.061 µs per
completed call on Packed before training. At that rate I'd save
6.1 s in 100 million calls and pay 357.1 s for [one fit](../../confidence/tables/training-cost.json).
The other layouts are in `tables/training.csv`.

I checked the [same three differences](../portable/README.md#three-predictions)
in the rebuilt ZIP. Pairing clients with backends saved 16.940 µs
on unmodified PostgreSQL on Packed. With those pairs the thresholds
saved 1.274 µs. Both differences were positive in all six schedules.
The two orders [agreed more closely](../reading.md#scatter) with
pairs in five of six, by 0.165 µs on average.
