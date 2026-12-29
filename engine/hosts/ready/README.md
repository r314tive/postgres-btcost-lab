# Carry the same programs to another Linux machine

Use this if you want to run the [two lookups](https://github.com/r314tive/postgres-btcost-lab/tree/main/engine/hosts)
without a compiler on the second machine. The package includes
experimental PostgreSQL builds and PostgreSQL Experiment Workbench.
Only use programs from a builder you trust.

I use a disposable x86-64 Ubuntu 24.04 system with Python 3.12,
Bash, the standard Linux utilities, glibc 2.39, zlib and Readline.
No existing database, compiler, Go, Git or Internet connection is
needed at run time.

Use an ordinary user with six CPUs, local sockets, loopback port
15633 and Linux process counters. Allow several GiB free.
`/tmp/bt` must be unused and executable. The library search path
is part of the build. Use the [source kit](https://github.com/r314tive/postgres-btcost-lab/blob/main/engine/hosts/linux.md)
if you need a different directory or Linux distribution.

## Run the package

Extract `btcost-ready.tar.gz` in a clean private folder.
Use `direct` only if Linux booted on the hardware. Otherwise choose
`guest`, `container` or `unknown`. The label is checked against VM
hints. An absence of hints can't establish a direct boot.

```sh
umask 077
tar -xzf btcost-ready.tar.gz
cd btcost-ready
sha256sum --quiet -c SHA256SUMS
python3 -I -B bench.py --kind direct
```

This creates temporary clusters and verifies the controls. It checks
the installed hashes of five servers, two clients, libpq, pgbench
and Workbench. You can specify six CPUs with `--cpus 0,2,4,6,8,10`
using the actual CPU numbers. Keep the kernel settings unchanged.

Then use the same user, machine and directory to run all six schedules.

```sh
python3 -I -B bench.py --finish
```

To do both steps in a single run, add `--round all` to the first
Python command and omit `--finish`. To stop between clusters in
the full run, create `/tmp/bt/full/lab/pause`. Keep incomplete runs
separate. There is no automatic restart or removal of old results.

Open `/tmp/bt/tables/local.html`. Save `/tmp/bt/full/samples`.
The controls alone are in `/tmp/bt/test/samples/check` after a
two-step run. Nothing is uploaded. Review the raw records, which
include machine details, process IDs and timestamps, before sharing.

## Make the package

On the build machine, first complete [the source kit controls](https://github.com/r314tive/postgres-btcost-lab/blob/main/engine/hosts/linux.md#check-first)
at `/tmp/bt`. Use the same extracted source kit and the same Go tree
that built Workbench. From the directory containing `pack.py` run

```sh
python3 -I -B pack.py /path/to/btcost-linux "$(go env GOROOT)" btcost-ready.tar.gz
```

The builder rechecks the control records and program hashes. It
keeps one copy of the PostgreSQL installation and the separate server
binaries. The launcher makes private copies, rechecks the hashes and
uses the original Workbench driver. No temporary database is packed.

`source` in the archive contains the lab scripts and patches.
The PostgreSQL notice is in `source/COPYRIGHT.postgresql`. See
`runtime/wb/LICENSE`, `runtime/wb/NOTICE`, `runtime/wb/third_party`
and `go` for the other notices.
