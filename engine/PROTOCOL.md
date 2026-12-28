# Two changes to the planner

I used [five known cases](../NEXT.md) for development. Repeating them
can tell me if a proposed change fails on those cases. It cannot tell me
how often it would fail elsewhere.

A run gets a fresh cluster, load, build, transaction horizon and
maintenance operation. Each run has two free and four forced lookups.
B counts shared and local buffer hits and reads at the plan root.
A wrong result or a missing control invalidates the run. I report
latency separately.

## Controls

[PostgreSQL](https://github.com/postgres/postgres/tree/9a96fa1fb5bb237355a81ae9580365c4193bb0fe)
uses 8 KiB blocks on Linux x86-64.
[Workbench](https://github.com/r314tive/postgres-experiment-workbench/tree/165b9eded991c9604c072c9f0d8580ec822b023e)
runs unchanged with Go 1.26.12. [batch.py](batch.py) runs base twice
on each of the five loads and stops on a change in tree shape, index
names or B. Next come 20 cases on four builds, followed by those 80
runs in reverse order. Two rounds can reveal a discrepancy. They give
little information on the distribution of latency.

Before the queries, [trial.py](trial.py) calls `pg_stat_force_next_flush`,
reads the catalog and checks the prepared transaction. Cumulative
statistics can lag or include changes already counted by `ANALYZE`.
The script also checks the returned rows.

## Hypotheses

1. [bridge](patches/bridge.patch) lowers two cost terms for a simple
   unique text key without INCLUDE when the horizon and compact history
   suggest an earlier plain scan could have marked old items. The
   expected improvements are t002808, t002827 and t002844. Try the
   first read, a bitmap, other keys and the cost of checking the horizon.
2. [seen](patches/seen.patch) lowers the estimated heap work only after a
   local scan returned several TIDs for one selected row. Charge for the
   earlier scan. Repeat it with the same key and the adjacent one. The
   observation alone proves neither key identity nor an LP_DEAD change.

Each patch applies separately to the same clean source. Both use
internal statistics. Checking the horizon can involve a process array
scan. Concurrent planning cost remains open.

## Rejection rule

Compare bridge with project. Improve at least one double loss on each
round, with no increase in B on any other key. Keep B at most 5 on key 7
of t002854 after release and ANALYZE. Also reject any paired loss with
the first execution included. The first call changes the history.
Key 7 runs before key 8. Forced controls run later in the same cluster.

Compare seen with project after identical prior work under the same
gain and loss rule. Unchanged plans give no evidence of improvement.
Include the observation before claiming a return on an extra scan.

## Further inputs

[design.py](design.py) uses seed 7609042451250 for 12 configurations
and four horizon and maintenance combinations. The cases exclude earlier
versions tuples by row and update counts, padding, INCLUDE, plan mode
and random_page_cost.

The [first draw](frozen/holdout-original.json) exceeded the generator's
2,000-row limit before any new SQL ran. I capped 2,037, 2,220, 2,401
and 2,429 at 2,000 in the [accepted file](frozen/holdout.json). All
other parameters and the seed stayed fixed. The builds were frozen
before measuring these cases. Further tests can locate the boundary
of a failure. The original rejection stands. Tuning needs a new sample.
