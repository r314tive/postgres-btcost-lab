# What did the decision cost?

I planned these runs after the first comparison. I held the ktrain table
fixed and kept each series separate.

## Alternating keys

kstream and kmixed use identical SQL. Each 400-call block uses a fixed
permutation of parameters with 0, 5, 10, 25, 50 or 100% of calls on
keys with long chains. Five histories have one such key. Dual has two,
so a single slot can be evicted. State persists between blocks.

Each history has the same number of calls. I enumerated all 46,656
assignments of six shares to six histories. For each attainable total
I kept the worst and best saving. These are exact over the measured
medians. They leave timing noise out. JSON uses the history order in
`order`.

## Starting the wrapper

In kproof the wrapper and its children each create expression contexts
and result slots. In kfast the top node has no expressions of its own.
It passes through the active child's slot and keeps the top-level result
description. Only the lab CustomScan gets this initialization.

In an earlier attempt I used the child's descriptor. On job four,
kverifyothercommit could not find column ver in the record. I excluded
the first three development jobs and that error, restored the top-level
descriptor and restarted the same checks in the same order.

ksimple replaces the table with U ≥ 384 and V ≤ 128. Confidence bp
is a Boolean encoded as 0 or 10000 here. Both builds check continuation
and limit reuse. kauto also permits the switch when auto mode selects
an eligible generic plan with no parameter values at planning.

kheld adds 24 workloads, 12 with 2,000 rows and 12 with 20,000. Extra
rows use a disjoint ver range. The query stays fixed. The cases include
frequent versions and stale statistics on both columns. I compared native,
khint, kproof, kfast and ksimple in four rounds and checked kproof against
kfast on execution counters.

## Sparse prefixes

ksparse varies tenant count with one match on ver = 7 and 2,000 or
20,000 rows. Tenant changes follow ANALYZE. In i20kfresh I run ANALYZE
again. Looking for the next nonempty batch may visit many leaves even
when there is no second match.

## Synchronous client

In kwire the Workbench session holds the writer open. psql invokes a
local executable built from [wire.c](wire.c). It opens another Unix
socket to the same disposable cluster. Use only a trusted build on an
isolated host.

I prepare identical SQL under baseq and testq, with selection off and
on. PQexecPrepared sends two parameters. Each name gets 12 warm-up
calls and one EXPLAIN. For each condition I time eight blocks of 160
synchronous calls in AB BA BA AB order, checking field counts and
values. Each adjacent pair gets identical parameters. Key 7 receives
0, 10, 50 or 100% and key 8 the remainder. I use autocommit or include
BEGIN and COMMIT for the block. The timer excludes connection, setup,
warm-up and changing application name.

First I force generic plans. After DEALLOCATE ALL I prepare both names
again in auto mode in the same session. A negative hint can survive.
I record custom_plans and generic_plans in both modes. Native is A/A.
In auto mode kfast should also be A/A, while kauto allows a switch on
an eligible generic plan.

I take the median paired difference across clusters per history and
also compare with a separate native build. Reported p95 is the median
of within-block p95 values excluding the outer BEGIN and COMMIT.

Core regression tests mostly exercise the disabled path. Separate
Workbench controls enable it and check missing rows and changes to an
active plan. Assertion runs stay separate.

## Where did the time go?

kphase and kdiff use six kwire inputs on fresh clusters. Each of two
builds gets four rounds. In auto mode I keep baseq and testq and compare
one call at a time, 256 calls in a pipeline with one Sync, and 256 SPI
calls inside DO. All use the same prepared query and check the result.
BEGIN and COMMIT are outside the timer. DO setup is included.

A temporary function loads [phase.c](phase.c) in the measuring session.
It times ExecutorStart, ExecutorRun, ExecutorFinish and ExecutorEnd for
SELECT with an IndexScan or CustomScan root. Each block must have 256
starts and ends. This covers any result delivery inside those calls.
I read CLOCK_PROCESS_CPUTIME_ID and ru_nvcsw for the backend. These
also cover parts of the surrounding control queries. I check the index
counters in the same transaction. An aborted probe can add a search
without returning a TID.

In kphase I took `pg_stat_get_xact_idx_*` readings only at the end.
They included prior calls on this server. Native showed 282 U searches
after 26 setup calls and 256 queries, then 538. I kept kphase times
separate and dropped those counts. In kdiff I used
[diffclient.c](diffclient.c) to read both ends of a block in one
transaction. I verify the difference, 256 control U searches and the
source of the TIDs delivered.

I average four blocks per arm, subtract baseq from testq, take the
median of four rounds and then the mean across six histories. Rates
are per call. Client and server work overlap in a pipeline. Subtracting
two timers cannot isolate network cost. I keep instrumented runs out
of the main timing comparison.

## Four steps in the B-tree

One setup query in klimitchecks stopped before timing because native
lacked pageinspect files. I installed pageinspect, amcheck and pgstattuple
from the same build, checked the postgres SHA-256 and resumed at the
first unfinished job with the same order. The kautoassert core rerun
passed again. The archive keeps the last log.

In kbound and kcache each new V probe gets four operations in total.
I charge one at a primitive start in `_bt_first` or an attempted
neighbour read in `_bt_readnextpage`. Zero disables the mechanism.
A positive field holds remaining work plus one. Minus one means aborted.

A low-level NULL on exhaustion cannot certify end of scan. The executor
checks the flag and drops V even if the first page had matches. No
rows have been returned yet. It continues U from its first batch.
Accepting V removes the limit before ordinary row delivery. U and
a V scan started from a positive hint run without the cap.

I set four after ksparse, repeated its nine queries and tried 12 more
histories on 4,000 and 28,000 rows. kbound keeps one slot. kcache has
four with circular replacement. The cap places no upper bound on
buffer accesses, internal comparisons, latency or waits.

klimitchecks and klimitassert check results separately. The requested
row is early in early and in a later prefix in late. In decoy an early
version match belongs to another code. I also test empty and NULL cases.
Assertions can affect plan shape and probe size. I exclude their times.

## Leaf order

In kleaves I ran bt_index_check and pageinspect before the diagnostic
query. For each V page I recovered block number and sibling links.
I checked the leaf count against pgstatindex, one left boundary,
no cycles and the backlink on each move. Ranks in leaves.json start
at one in tree order. Physical block numbers can differ from that order.

kmap and kmapcap log starts in `_bt_first`, right moves in
`_bt_readnextpage`, pages in `_bt_readpage` and direct `_bt_checkkeys`
calls including the high key. Each capped walk must match a prefix
of the full one. The array holds 192 pages. An incomplete trace fails
analysis.

## Did counting rows change the scan?

Two inspections in kleaves disagreed on dead marks. Between them I
ran `count(DISTINCT tenant)` along with a count of visible version
matches and statistics. I added three controls outside the timing runs.

- kpristine runs both lookups before installing diagnostic extensions.
  The SQL through the second EXPLAIN matches ksparse, kpair or
  klimitchecks byte for byte. I map leaves afterwards. The original
  history and earlier U lookup of key 9 stay in place.
- kobserve runs the aggregate under EXPLAIN ANALYZE before key 7.
  I count LP_DEAD via bt_page_stats and bt_page_items immediately
  before and after, check links, sizes, item counts, free bytes and
  plan type, then repeat the aggregate for the visible count.
- kheap allows only a sequential plan during the aggregate and restores
  settings before the main query. I verify the actual plan per table.
  Each case and series gets its own cluster.

A dead mark counts a leaf item, which can contain several TIDs.
In kleaves, check_items_marked precedes the aggregate and marked_at_survey
follows it. In kpristine both come after the two lookups and before the
aggregate. The old receipts stay unchanged and separate from timings.
