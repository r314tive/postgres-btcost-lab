# Which key did the other session update?

I queried key 7 twice. The planner saw the same 12 bytes and estimated
8.42 both times. On one table I wanted the unique index. On the other
I wanted the version index.

| Where I made 1,061 updates | U on code | V on version | Sequence with U | Sequence with V |
| --- | ---: | ---: | ---: | ---: |
| Key 6 | 3 | 8 | 28 | 35 |
| Key 7 | 20 | 9 | 45 | 36 |

B counts buffer accesses at the plan root. The sequences include 22
accesses for key 9. These are the choices made by compact and project
on paired clusters. Forced scans ran later in a different state.

[Change the mix](explorer.html) · [Calculations](boundary.py) · [All builds](results.md) · [SQL](sql/) · [Records](evidence/)

## What was the same?

An old transaction held back cleanup while I updated key 9 1,199 times.
After release, another session updated one row 1,061 times and restored
the original `ver`. I ran ANALYZE while the write was in progress.
The writer committed before the scan of key 9. Then I queried 7 and 8.

The old versions were on [key 6](sql/normal-pinned-key6.sql) or
[key 7](sql/normal-pinned-key7.sql). Both runs collected statistics.
Their publication time can vary. In a separate pair I disabled statistics
on the writer alone for [6](sql/silent-pinned-key6.sql) and
[7](sql/silent-pinned-key7.sql).

The [C probe](patches/probe.patch) at the discount and the
[recorded comparison](boundary.json) agree. OID was 16436, xmax 1897
and numDead 1199. Estimated dead tuples and updates were both 1199.
HOT updates and deletes were zero. There were 61 pages both at ANALYZE
and at planning. The writer had released its lock. The slot described
the earlier scan of key 9.

A rule using only those fields and the common query has to give the
same answer twice. U loses 11 accesses when I updated 7. V loses 5
when I updated 6. More bits for the same fields cannot distinguish
these cases. Other observations might.

If p is the share of histories with updates to key 7, the first lookup
costs `3 + 17p` on U and `8 + p` on V. U wins below 5/16. For the
sequence, compare `28 + 17p` with `35 + p`. The boundary moves to 7/16.

## What if I reuse the plan?

Another session kept its writes to 7 open through dblink. A previous
scan of key 9 had marked dead items. In one test the writer started
after PostgreSQL had chosen a generic plan. I
[recorded its generation](patches/cache.patch) on each retrieval.

| Build | First scan of 9 | EXECUTE on 9 | Four calls on 7 | Key 8 | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| project | 22 | 8 | 5 + 5 + 5 + 5 | 5 | 55 |
| compact | 22 | 3 | 21 + 21 + 21 + 21 | 3 | 112 |
| lease | 22 | 3 | 8 + 5 + 5 + 5 | 5 | 53 |

Compact kept generation 1 for all six calls. Lease moved to 2 after
the first. Compare [reuse](sql/repeat-pinned-reuse.sql) with
[DISCARD PLANS](sql/repeat-pinned-discard.sql). Project had already
read V for 9. Going back to V after U cost three extra accesses on the
first 7. Starting the writer before planning also gave 21 against 8.
A cache change alone would miss that case.

## What fit in the hint?

- [ten](patches/ten.patch) stored the full OID and xmax and a 16-bit
  count in five uint16 fields. I checked the size at build time and in
  the [symbol table](builds.json). Across 194 paired sequences and 428
  automatic executions the path, estimate, B and plan generation
  matched [compact](../signal/README.md), including the losses.
  The [10-byte bound](encoding.md) assumes exact comparisons of three
  independent full-range fields. It says nothing about RSS or CPU.
- [six](patches/six.patch) dropped xmax. It kept the 16 wins and 220
  ties in the old series. A commit with statistics off changed xmax
  alone in stress/off. Six took 18 against ten's 8. In unrelated, an
  unrelated commit also made ten decline.
- [four](patches/four.patch) kept just the OID. Partial coverage across
  keys took 22 against 10. Without the OID [two](patches/two.patch)
  took 22 against 8 after a different index had the same count.
  [three](patches/three.patch) and [tiny](patches/tiny.patch) restricted
  the OID range. Four wins without losses in stress/tiny came from two
  executions of one sequence. High OIDs lost the original gain.
- [lease](patches/lease.patch) used six bytes. Ten of 16 gate sequences
  won, six tied, seven individual queries lost. Stress found two losing
  sequences. Reading the next XID takes XidGenLock in shared mode. The
  patch affects transient plans with saved_xmin and cannot guarantee
  the table stays unchanged until execution.
- [early](patches/early.patch) and [earlyoid](patches/earlyoid.patch)
  rechecked the count after releasing the leaf buffer, with an extra
  statistics read. Both and [holdten](patches/holdten.patch) lost two
  of 37 repair sequences. The twins pair broke all three.
- [fit](patches/fit.patch) and [fitten](patches/fitten.patch) declined
  when page counts looked high. They tied on all 122 queries.

I found no variant that retained the gain and passed every new check
against project. The [next test](../dispatch/README.md) uses the bound
parameter during execution and charges for choosing the path.

## Reproduction

The unmodified [Workbench](https://github.com/r314tive/postgres-experiment-workbench/tree/165b9eded991c9604c072c9f0d8580ec822b023e)
ran 1,511 accepted clusters across 23 builds of
[PostgreSQL](https://github.com/postgres/postgres/tree/9a96fa1fb5bb237355a81ae9580365c4193bb0fe)
with common tracing. All 10,923 plans had zero shared reads at the root.
The counts cannot establish CPU or disk latency.

[Protocol and exclusions](protocol.md) · [Twins](twins.md) · [JSON](results.json) · [Core tests](core.tap)

Run from the repository root with Python 3.10 or later.

```sh
cd engine/budget
python3 -B verify.py
python3 -B budget_report.py
python3 -B boundary.py
python3 -B -m unittest -q
```

[ten-on-postgres.patch](ten-on-postgres.patch) includes project.
Apply it to the pinned clean source with
`git apply /path/to/ten-on-postgres.patch`. Check its contents here with
`python3 -B combine.py /path/to/pristine/postgres`. The measured runs
also used cache.patch. The separate [core run](core.sh) used just the
combined patch and passed 243 tests.

Use the [Linux prerequisites](../README.md#fresh-linux-replay) on a
disposable host with dblink, a socket in the data directory and prepared
transactions enabled. From the repository root run
`bash engine/budget/replay.sh /path/to/postgres /path/to/workbench /tmp/bt-run`
with a new destination. I ran the stages separately on isolated ports.
The combined wrapper was syntax checked only.

[Attribution](../../README.en.md#attribution) · [PostgreSQL copyright](../../COPYRIGHT.postgresql)
