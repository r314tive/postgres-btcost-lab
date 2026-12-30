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

I have [the control](complete/check) and the [first three schedules](complete)
from a new run with this script. I saved each before the guest
finished. The three timed schedules cover 106,168,320 calls.
I haven't included this run in any estimates.

To check the first half, run from the repository root.

```sh
set -e
for i in check 1 2 3
do
  python3 -B engine/hosts/readback.py "engine/hosts/rounds/complete/$i"
done
```
