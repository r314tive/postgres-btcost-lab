# Carry one file to Ubuntu

I put the [checked build](README.md) and the [offline reader](../save.md)
in one Python zip application. I publish the builder here. The application
contains compiled programs. Use a copy made by someone you trust and
check its SHA-256 before running it.

## On the test machine

Use Ubuntu 24.04 x86-64 with Python 3.12, six available CPUs,
an ordinary account and a private directory. See the [requirements](README.md).
Leave the kernel settings alone.
Allow a few GiB of space and an unused `/tmp/bt` on an executable
filesystem. No network or compiler is needed.

For a **known direct Linux boot**, copy just `btcost-ubuntu.pyz` and run

```sh
python3 -I -B btcost-ubuntu.pyz --kind direct --save "$HOME/run.zip"
```

Choose `guest`, `container` or `unknown` as appropriate. The label
comes from the operator. A check for conflicting hints can't certify
a physical machine. Add `--cpus 0,2,4,6,8,10` to choose six CPU numbers
yourself. Replace the example with available CPUs.

The program checks the controls first and then runs all six schedules.
The output file must be new. Open `/tmp/bt/tables/local.html`.
The time saved already includes deciding which index to use.

## Take the result home

Keep the ZIP on a persistent disk. It contains the records, lab
source, eight tables and the local page. Nothing is uploaded. Review
machine details, process IDs and timestamps before sharing.

Check the printed SHA-256 against the saved file. To recheck the run
without PostgreSQL or Workbench, use the same application on either
machine with Python 3.10 or later. On Windows use `py` for `python3`.

```sh
python3 -I -B btcost-ubuntu.pyz --check "$HOME/run.zip"
```

## Compare two runs

Keep the two ZIPs in the order you want to read them.

```sh
python3 -I -B btcost-ubuntu.pyz --compare first.zip second.zip --save runs.html
```

This checks both runs before writing a local page. It refuses to use
a run twice, checks the index paths and lists any program hashes that
differ. The page shows six schedules per run and the decision cost
over replay. No server, network or browser extension is needed.

I use the same build on both machines when possible. A direct run
and a guest run on different machines can differ for many reasons.
The page keeps their estimates and intervals separate.

## Keep a copy during the run

If `/tmp` won't survive a reboot, I use [rounds.py](../rounds/README.md)
to copy each finished schedule to a persistent directory. I can check
the copies and recover a ZIP from a full set. I also [rebuilt a ZIP](../rounds/README.md#from-the-repository)
from the files in this repository.

## Stop after the controls

Omit `--save` on the first command. To continue in the same boot, run

```sh
python3 -I -B btcost-ubuntu.pyz --finish --save "$HOME/run.zip"
```

To stop a full run between clusters, create `/tmp/bt/full/lab/pause`
during the run. Keep partial results separately. The program won't
resume an interrupted schedule or overwrite a run.

If the run finished but the ZIP wasn't saved, use the complete records.

```sh
python3 -I -B btcost-ubuntu.pyz --from-samples /tmp/bt/full/samples --save "$HOME/another.zip"
```

## Build the application

[Build the package](README.md#make-the-package) first. Then, from
this directory, run

```sh
python3 -I -B carry.py /path/to/btcost-ready.tar.gz btcost-ubuntu.pyz
```

Keep the hash it prints. The builder checks the package manifest,
launcher and pinned source kit. These checks cover accidental changes.
They don't establish who built the programs.
