# Two local PostgreSQL lookups

This is the Linux run from
[postgres-btcost-lab](https://github.com/r314tive/postgres-btcost-lab/tree/main/engine/hosts).
It includes the source, patches and earlier records used to generate
the workload. Build PostgreSQL and Experiment Workbench locally.

Use a non-root account on an idle, disposable x86-64 Linux host.
Use a private executable filesystem with several GiB free and a
short, unused absolute path (at most 35 characters). Allow six CPUs, local sockets, loopback port
15633 and access to your processes' scheduler counters. No existing
database is needed. The test creates and discards its own clusters.

I use Python 3.10 or later, Git, Bash, GCC, GNU Make,
tar, gzip, patch, Perl, Flex, Bison, taskset, sha256sum, the usual GNU
utilities and development headers for Linux, zlib and Readline.
No Python packages are needed.
[Workbench declares Go 1.23](https://github.com/r314tive/postgres-experiment-workbench/blob/165b9eded991c9604c072c9f0d8580ec822b023e/go.mod).
I built it with [Go 1.26.12](https://go.dev/dl/#go1.26.12).

For just the one-connection check, use two CPUs and a PostgreSQL bin
directory containing initdb, pg_ctl, postgres and pgbench. I check
the pgbench output format I saw on PostgreSQL 20devel. This doesn't
build Workbench or exercise the index rule.

```sh
python3 -B engine/roundtrip/pgbench.py /path/to/pg/bin --save select1.json
```

## Check first

From the extracted directory run

```sh
sha256sum -c SHA256SUMS
bash engine/hosts/linux.sh /tmp/bt --fetch
```

`--fetch` downloads the two pinned Git revisions and the Workbench
Go modules. To work offline, replace `--fetch` with the paths to a
PostgreSQL Git repository containing the commit and a clean Workbench
checkout at the stated commit. Put the Go modules in the local cache
beforehand.

```sh
bash engine/hosts/linux.sh /tmp/bt /path/to/postgres /path/to/postgres-experiment-workbench
```

- [PostgreSQL](https://github.com/postgres/postgres/tree/9a96fa1fb5bb237355a81ae9580365c4193bb0fe)
- [Experiment Workbench](https://github.com/r314tive/postgres-experiment-workbench/tree/165b9eded991c9604c072c9f0d8580ec822b023e)

The default run builds the servers, checks the replay diagnostic on
four clusters, checks 16 Workbench clusters and runs pgbench twice
in opposite directions. Those are controls. Don't use them for the
comparison. The default machine label is `unknown`. If a
check stops, keep the output and retry with a fresh path. To read
the controls again, run

```sh
python3 -B engine/hosts/readback.py /tmp/bt/h/samples/check
```

## Run all six schedules

Reuse the builds in `/tmp/bt`. Use `--kind direct` only if you know
Linux booted on the hardware. Otherwise use `guest`, `container` or
`unknown`. The script checks available VM hints. Their absence doesn't
prove a direct boot.

```sh
python3 -B engine/hosts/run.py /tmp/bt/r /tmp/bt/q /tmp/bt/full --round all --kind direct
python3 -B engine/hosts/host_report.py /tmp/bt/full/samples --out /tmp/bt/tables
```

Or add `--round all --kind direct` to the first build command for
a single run including controls. That puts the records in
`/tmp/bt/h/samples` and the tables in `/tmp/bt/tables`.

The default is six allowed CPUs, skipping known sibling threads.
To pick six yourself, add e.g. `--cpus 0,2,4,6,8,10` to both the
build command and `run.py`. Only the test process tree changes
affinity. Keep the kernel and power settings as you found them.

The full run uses 1,152 timed clusters and 212,336,640 Workbench
calls plus controls and pgbench. To stop after the current cluster,
create `/tmp/bt/full/lab/pause` during the two-command run. Keep
partial records separate. Pick a fresh destination to repeat a run.

## Read the result

Open `/tmp/bt/tables/local.html`. The page shows your result alongside
my two guest settings and works offline. It includes the timing
summaries and your operator label. It doesn't embed host details.
Keep the entire `samples` directory. The report can run on a
different machine, without PostgreSQL. Pass a second directory with
`--compare /path/to/other/samples` for a side-by-side comparison.

Times are wall time to the last reply divided by 960 completed calls.
A positive saving means the rule finished sooner with the choice
included. Even and Packed have the same number of lookups on key 7.
Even shares those calls. Packed gives them to one reader at four
readers. The replay cost is extra time over looking up a recorded
answer. Don't deduct it from the saving again.

The records include machine details, process IDs, timestamps and
Workbench output. Review them before sharing. There is no upload.
See the [protocol](https://github.com/r314tive/postgres-btcost-lab/blob/main/engine/hosts/protocol.md)
for the placements and the paired comparisons.
