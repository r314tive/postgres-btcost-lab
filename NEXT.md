# When would I stop charging for old versions?

I found four tables where [project](snapshot/project.patch) lost to
[v2](snapshot/v2.patch) on both keys. All four were among the 40 tables
where I had released the old transaction and only run `ANALYZE`. So was
the table where project saved 299 buffer hits on key 7.

These are root buffer counts for keys 8 / 7, with 8 KiB blocks.

| Load | v2 | project | What changed |
| --- | ---: | ---: | --- |
| [t002643](snapshot/summaries/t002643.json) | 3 / 8 | 9 / 9 | Sequential scan in place of the code index |
| [t002808](snapshot/summaries/t002808.json) | 3 / 3 | 5 / 5 | Version index in place of the code index |
| [t002827](snapshot/summaries/t002827.json) | 4 / 4 | 5 / 5 | Same, with random_page_cost at 1.1 |
| [t002844](snapshot/summaries/t002844.json) | 3 / 3 | 5 / 5 | Code index cheaper on both keys |
| [t002854](snapshot/summaries/t002854.json) | 4 / 304 | 5 / 5 | Version index cheaper on key 7 |

I'd already seen these results when I selected the cases. I used them
to test a mechanism. A new cost formula needs a separate sample.

## Change one thing at a time

The [original generator](snapshot/versions_sweep.py) had three combinations.
I added `pinned-analyze` so that I could vary release and maintenance
independently.

| Before reading | ANALYZE | VACUUM with index cleanup and ANALYZE |
| --- | --- | --- |
| Keep the old prepared transaction | pinned-analyze | pinned-vacuum |
| End it before maintenance | released-analyze | released-vacuum |

```sh
python3 -B matrix.py --out .generated/cases
```

[matrix.py](matrix.py) writes 20 SQL files and a manifest to a new
directory. It recovers the original setup and probe byte for byte in the
five `released-analyze` cases. The script runs offline.

For the SQL, use Linux psql with autocommit and a new disposable cluster
per cell and build. Set `max_prepared_transactions` to at least 1 and
disable autovacuum. The SQL creates tables, holds transaction `bt_hold`
and drops indexes inside transactions that roll back. Discard the whole
cluster if interrupted.

## What I wanted to check

1. Run the same binary twice on independent loads. Compare plan shape,
   result and B before reversing build order. Keep the first execution
   separate from the repeats.
2. Record revision, binary, settings and page size. Check the horizon
   and relation statistics. Inspect leaf pages, dead items and heap
   blocks on a separate copy where possible.
3. Keep the planner's choice and both forced controls. Removing an index
   and running an earlier query can each change the next measurement.
   Measure planning and client time separately.
4. Improve on project in at least one double loss. Keep all other keys
   at or below project's B and preserve the cheap path on t002854.
   Reject a wrong result immediately.

I ran the [matrix](engine/matrix.md) through
[Workbench](https://github.com/r314tive/postgres-experiment-workbench/tree/165b9eded991c9604c072c9f0d8580ec822b023e).
The [profile](https://github.com/r314tive/postgres-experiment-workbench/blob/165b9eded991c9604c072c9f0d8580ec822b023e/docs/profile-authoring.md)
needs DDL, SET, VACUUM and PREPARE TRANSACTION. A
[query](https://github.com/r314tive/postgres-experiment-workbench/blob/165b9eded991c9604c072c9f0d8580ec822b023e/docs/query.md)
on an existing schema would miss the history. The
[negative controls](https://github.com/r314tive/postgres-experiment-workbench/blob/165b9eded991c9604c072c9f0d8580ec822b023e/docs/sql-review.md)
include the v1 prefix regression and the v2 loss on t002854.
[The first execution](engine/MODEL.md) changed the result.

## Related checks

- [Wide key and prefix](https://www.postgresql.org/message-id/CALCfnuq%2BafHgsZ8-8U-NkbLCAXNAcPHoMSG-Rs%3D2Ri6Spxjj4A%40mail.gmail.com).
  Keep full equality, singleton ANY, a prefix and old versions together.
  A one-row estimate alone cannot establish uniqueness.
- [Multiple columns](https://www.postgresql.org/message-id/CALCfnuq3A%2BKvqvaceFFBZ6Pd8wN4MeUNPg7GxzxtZGmHsTTpRg%40mail.gmail.com).
  Check base relation rows, an ordered path with LIMIT and join estimates.
- [BitmapAnd](https://www.postgresql.org/message-id/CALCfnurpc0q8iwbz8%3DDRZB1x_xuc8V8HZG-0eRR8KsEXEb11Lg%40mail.gmail.com).
  A redundant predicate may save heap work. In the
  [earlier tests](snapshot/notes/horizon-results.md), 65 TIDs led to
  3 or 65 pages. Count exact and lossy blocks, rechecks and elapsed time.

A further control would update an indexed id on a wide unique key,
restore its value and compare full equality with a prefix. Let L be
the leaf count, N the estimated entries and P all index pages. If the
loss persists at `L ≤ N < P − 1` after subtracting the internal pages
exactly, I'd look at the heap blocks in the first bitmap.
