# What I used

I took the idea of timing candidate plans and keeping the PostgreSQL
plan when uncertain from [Kepler](https://arxiv.org/abs/2306.06798) and [Google's implementation](https://github.com/google/kepler).
Here I compare two scans with a small table of measured outcomes.
I did not reproduce RCE or SNGP. Even the same parameters can have
different costs after different transactions.

## PostgreSQL

- [nbtsearch.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtsearch.c) and [nbtreadpage.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c). A search for the next match
  can walk several leaves. One leaf can require many `_bt_checkkeys`
  calls. I count them separately.
- [btgetbatch](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtree.c). A first batch may leave another prefix search to
  do. I vary tenant count at a fixed ver.
- [pageinspect](https://www.postgresql.org/docs/current/pageinspect.html), [pgstattuple](https://www.postgresql.org/docs/current/pgstattuple.html) and [amcheck](https://www.postgresql.org/docs/current/amcheck.html). On separate
  clusters I count leaf items, TIDs in posting lists and dead marks.
  I exclude high keys, cross-check leaf totals and run the B-tree
  check. Physical TIDs, visible rows and the first batch can differ.
- [batchscan.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/index/batchscan.c), [tableam_indexscan.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/table/tableam_indexscan.c) and [indexam.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/index/indexam.c).
  A scan can reuse its own batches. The table AM finishes with them
  before btendscan. This is where I tested retaining a free context.
- [slab.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/mmgr/slab.c) and [pg_backend_memory_contexts](https://www.postgresql.org/docs/current/view-pg-backend-memory-contexts.html). Slab handles
  equal-size allocations. I checked retained bytes and active blocks
  separately because SlabStats treats fully free blocks differently.
- [libpq pipelines](https://www.postgresql.org/docs/current/libpq-pipeline-mode.html). I send prepared calls before reading ordered
  replies and check every result and Sync boundary. Synchronous calls
  wait for one reply at a time.

I rebuilt controls on clean source for the earlier [LP_DEAD](https://github.com/r314tive/postgres-btcost-lab/tree/8f353a538cac7c570c51d2e022b1b0c67e39c055/engine/signal),
[two-session](https://github.com/r314tive/postgres-btcost-lab/tree/8f353a538cac7c570c51d2e022b1b0c67e39c055/engine/budget) and [frequency](https://github.com/r314tive/postgres-btcost-lab/tree/8f353a538cac7c570c51d2e022b1b0c67e39c055/engine/dispatch) cases. Project and compact are
experimental builds.

## Other projects

I used these to think about the controls. I did not install their
extensions for the timings.

| Project | Relevance to this test |
| --- | --- |
| [pg_query_internals](https://github.com/petergeoghegan/pg_query_internals) | Peter Geoghegan's SQL for inspecting B-trees and buffers. I checked leaves and candidates separately. |
| [pg_hexedit](https://github.com/petergeoghegan/pg_hexedit) | Byte-level page inspection. The bundled PostgreSQL tools sufficed here. |
| [AQO](https://github.com/postgrespro/aqo) and [pg_qualstats](https://github.com/powa-team/pg_qualstats) | Estimate errors and predicate frequency. I set frequencies explicitly on synthetic data. |
| [HypoPG](https://github.com/HypoPG/hypopg) | Plans with hypothetical indexes. To time both first batches I needed two physical indexes. |
| [pg_learned_btree](https://github.com/leiysky/pg_learned_btree) | A small integer model inside nbtree for write-side splits and cleanup. My decision happens on reads. |
| [pageinspect_inspector](https://github.com/louiseGrandjonc/pageinspect_inspector) and [pg_pageinspect_plus](https://github.com/harukat/pg_pageinspect_plus) | Page views and extra inspection. My map overlays the measured walk on sibling links from pageinspect. |
| [postgresql-leapfrog](https://github.com/ibrohim238/postgresql-leapfrog) | Ordered intersection on a common key. U and V have different orders and their first batches can be incomplete. |
| [Bao](https://github.com/learnedsystems/BaoForPostgreSQL) | Feedback from measured costs. I compare two specific scans on separate clusters and charge for failed switches. |
| [pg_stat_kcache](https://github.com/powa-team/pg_stat_kcache) | Process resource use. In kdiff I read CPU time at block boundaries inside the backend. |

## When a read changes the next read

The [EXPLAIN discussion](https://www.postgresql.org/message-id/CAH2-WzkRqvaqR2CTNqTZP0z6FuL4-3ED6eQB0yx38XBNj1v-4Q%40mail.gmail.com) and [manual](https://www.postgresql.org/docs/current/using-explain.html) distinguish search starts
from work within each search. In kpristine I check both against the leaf
chain. An [index bloat estimate](https://github.com/ioguix/pgsql-bloat-estimation/blob/master/btree/btree_bloat.sql) can flag an index-wide difference.
I measured density, dead items and actual leaf positions directly.

In this revision [heapam_indexscan.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/heap/heapam_indexscan.c#L813-L829) can report a dead TID.
[tableam_indexscan.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/table/tableam_indexscan.c#L318-L431) calls the index method at batch completion.
[btkillitemsbatch](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtree.c#L405-L542) can mark an item LP_DEAD, with an additional
condition for a posting list. During a [forward leaf scan](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L229-L263) with
dead items ignored, ItemIdIsDead precedes `_bt_checkkeys`. That is why
I tested whether a diagnostic read changed the subsequent scan.
