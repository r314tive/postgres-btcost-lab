# One visible row, 304 buffer accesses

**[Runtime index selection with fallback (Russian)](engine/confidence/README.md)** · [Measurements](engine/confidence/results.md) · [Cost of information](engine/confidence/decision.md) · [Interactive comparison](engine/confidence/explorer.html)

**[Concurrent writes, key switches and stale generic plans (Russian)](engine/budget/README.md)** · [Feedback size and paired measurements](engine/budget/results.md)

**[B-tree instrumentation and LP_DEAD feedback (Russian)](engine/signal/README.md)** · [614 Workbench runs](engine/signal/results.md) · [Experimental PostgreSQL patch](engine/signal/compact-on-postgres.patch)

[Workbench experiment engine](engine/README.md) · [Paired decisions and SQL reproductions](engine/results.md) · [Finite decision model](engine/history.json)

[Русский](README.md) · [Raw plans](snapshot/records/t002854.json.gz) · [Trial summary](snapshot/summaries/t002854.json) · [Replay](snapshot/replay.md)

The same table has two account codes. Each lookup returns one visible row. One code has a history of 11,960 updates. The other code has none. In trial t002854, PostgreSQL with the proposed v2 change estimated a total cost of 8.41 for either lookup. Both plans used the unique code index.

| Path in this trial | Unchanged key | Updated key |
|---|---:|---:|
| Unique code index, selected by v2 | 4 | 304 |
| Version index, selected by base and project | 5 | 5 |

These are measured buffer accesses. Count shared and local hits and reads once at the root of EXPLAIN ANALYZE. An access may revisit a page. Latency and physical reads are separate measurements.

**One access saved on the unchanged key costs 299 more on the updated key.** Holding the costs fixed, those paths break even at one updated-key request in 300. That threshold applies to this table. It changes with the distribution of versions across keys and heap pages.

## What to check

1. **Can the experiment detect a regression?** In [the original review](https://www.postgresql.org/message-id/CALCfnuq%2BafHgsZ8-8U-NkbLCAXNAcPHoMSG-Rs%3D2Ri6Spxjj4A%40mail.gmail.com), a competing index exposed a prefix regression. The lab reproduced 10 → 16,678 buffer accesses for that query with v1. The narrower v2 restored 10 while preserving the full-key improvement. Both controls are inside [baseline.zip](snapshot/baseline.zip).
2. **Does a more elaborate fix always help?** Across the 176 paired version-history loads, project beat v2 on the updated key and lost on the unchanged one 89 times. There were 83 pairs tied on both keys and four where project lost on both. All four involved a released transaction horizon followed by ANALYZE alone. The table above came from that same group.
3. **Which observation would change the decision?** [matrix.py](matrix.py) generates 20 follow-up SQL scripts from those four cases and the opposite example. It varies the transaction horizon and vacuum independently. Generation is verified. The follow-up database runs remain open.

## Reproduce the analysis

From the repository root, use Python 3.9 or later with its standard library.

```sh
python3 -B mix.py --verify
python3 -B mix.py --case t002854
python3 -B mix.py --hot 0.02
python3 -B mix.py --hot 0.02 --horizon dirty
python3 -B snapshot/audit.py snapshot
python3 -B snapshot/replay.py snapshot/records/t002854.json.gz
```

All commands above are offline. The last checks the recorded inputs without running SQL. To rebuild PostgreSQL and replay a trial use the [Linux instructions](snapshot/replay.md). Use disposable clusters exclusively. The generated SQL uses prepared transactions, creates fixtures and changes index availability.

The [snapshot](snapshot/README.md) contains 2,991 loads and 182,828 plans with PostgreSQL 20devel at [9a96fa1](https://github.com/postgres/postgres/tree/9a96fa1fb5bb237355a81ae9580365c4193bb0fe), Linux x86-64, 8 and 32 KiB blocks. The [frozen protocol](snapshot/frozen.json) selected btmiss before the 365 held-out loads. Its root buffer counts tied project on all 919 queries. The workload analysis in mix.py is retrospective. It reweights fixed measurements and cannot capture changes caused by later reads. The 8 KiB regression tests passed on project and btmiss. The 32 KiB tests had the same 30 mismatches as baseline. These patches are research prototypes.

## Attribution

- [Ishay Wayner’s original proposal](https://www.postgresql.org/message-id/CANU4r6vPTPahHuojPh-50m1RoBLo-rkZ2WPLt2ULc-4SN7XbKA%40mail.gmail.com), [Ilmar Yunusov’s review](https://www.postgresql.org/message-id/CALCfnuq%2BafHgsZ8-8U-NkbLCAXNAcPHoMSG-Rs%3D2Ri6Spxjj4A%40mail.gmail.com) and [the v2 response](https://www.postgresql.org/message-id/CANU4r6t6%3D_ZDabF7VGEKRSQ7r2Grw6MUQA%3Dt4qoGA-%2B2WjC8rw%40mail.gmail.com). The lab extracts the selfuncs.c changes from the two proposals and compares them with experimental alternatives.
- The initial study also adapts [AutoReviewer cases](https://autoreviewer.hackorum.dev/p/postgres/t/t260628/v/3). The README inside baseline.zip gives the individual case references.
- [PostgreSQL copyright and permission notice](COPYRIGHT.postgresql) applies to the PostgreSQL material included here. The original source revision is pinned above.
