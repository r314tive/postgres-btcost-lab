# Change the number of matches

This runs four local connections with [the same number of lookups](plan.md)
at three different counts in the second index. It uses six CPUs,
a non-root Linux account, a private directory on an executable
filesystem and loopback port 15633. I use a fresh working directory
named `/tmp/bt/v`. Keep the previous build in place.

## After the Ubuntu controls

Use the [application](../hosts/ready/one.md) on a spare x86-64
Ubuntu 24.04 system. For this additional test put [probe.py](probe.py)
next to the extracted [Linux kit](../hosts/linux.md) or
[btcost-ready](../hosts/ready/README.md). Leave the contents of the
kit alone. On a machine booted directly into Linux, run

```sh
tar -xzf btcost-linux.tar.gz
(cd btcost-linux && sha256sum --quiet -c SHA256SUMS)
python3 -I -B btcost-ubuntu.pyz --kind direct
python3 -I -B probe.py /tmp/bt/v --checked /tmp/bt/test
```

Use `guest`, `container` or `unknown` when appropriate. If the
application has already completed its controls in the same boot,
use just the last command after checking the kit. The script reuses
the ten programs, operator label and six CPUs. It needs no compiler.

## After a source build

If you used [linux.sh](../hosts/linux.md#check-first) at `/tmp/bt`
instead, run the following from the directory with `probe.py`.
It will compile the clients. Here, too, use `direct` only for a
known physical boot.

```sh
python3 -I -B probe.py /tmp/bt/v --build /tmp/bt/r /tmp/bt/q --kind direct
```

You can specify six CPU numbers with `--cpus` as on the
[original run](../hosts/linux.md). I keep the kernel settings
unchanged. To run just the two control tables, add `--stage vcheck`
and use a different new directory, such as `/tmp/bt/c`.

## Keep the samples

The default is the control and six schedules. A complete run has
288 timed clusters and 70,778,880 measured calls. To stop between
clusters create `/tmp/bt/v/lab/pause`. Keep partial runs separate.
Preserve `/tmp/bt/v/samples` on a persistent disk. These samples
include machine details, process IDs and timestamps. No results
are sent. The [original ZIP](../hosts/save.md) covers a different
experiment.

To read one schedule on the same machine, run

```sh
python3 -I -B probe.py /tmp/bt/v/samples/v1 --read
```

To read all six on another machine, use the same revision of the
repository and copy the samples there. From `engine/matches` run

```sh
python3 -B check_matches.py --local /path/to/samples --out tables-local
```

In `estimates.csv` use `mix=packed`, `measure=within`, `contrast=drop`.
Positive means I saved less time when there were 112 index entries
than when there were 16. The times include the decision.
`against_stock` compares with an unmodified server. `cost` estimates
the extra time to choose over a recorded path on a separate build.
