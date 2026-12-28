# Why I kept these controls

For `code = $1 AND ver = $2` the planner has already chosen the unique
index U. Now that I have the parameters, would I pay to open V(tenant,
ver) too? I count the cost of looking, declining and ending the scans.

The links below point to the earlier records at the revision I used.
The original notebooks are in Russian.

## Cost and alternatives

- The [formulas](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/formulas.md), [2,991 loads](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/conclusion.md) and [919 queries on 365 held-out
  loads](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/holdout-results.md) gave different buffer rankings across builds. I use the
  pinned unmodified server as the reference and report buffers, events
  and time separately.
- [Two histories](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/twins.md) with the same observations had different winners.
  A [version penalty](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/seq-minimax.md) could turn a point lookup into a sequential
  scan. I only wrap U when it already won. In kpair I measure the loss
  from choosing with insufficient information.
- The [same statistics](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/prefix-results.md) and cost of 8.55 went with 5 or 4,014
  accesses. [ANALYZE](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/refresh-results.md) could reverse the ranking. I use version
  frequency and prefix count as reasons to decline, then test stale
  statistics and new values. I assume no free refresh per call.
- Two [LIMIT candidates](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/budget-results.md) could take 144 accesses instead of five.
  The [first leaf](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/first-results.md) could hide 40 or 21,020 further checks. In kproof
  I looked for another batch. In ksparse, proving its absence was
  expensive. I capped work in klimit and traced it in kleaves.

## What happens inside the scan?

- [Density](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/density-results.md), [separators](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/separator-results.md), [position in the leaf](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/jointleaf-results.md) and
  [search phase](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/phase-results.md) matter. Exact event counts on 208 cases still
  left limits on what the root could predict. Changing id took time
  from 53 to 341 µs. I count starts, leaf visits and key checks
  separately. A four-step limit leaves comparisons and waits variable.
- [Skip scan cost](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/tid-results.md) rose 8.34 times with the same 48 searches.
  [TID position](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/edge-results.md) moved the count from 28 to 1,585 accesses.
  In kpair, ksparse and klimit I vary prefixes. Disjoint first batches
  cannot establish an empty result.
- [Visibility](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/cold-results.md) and [version locality](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/horizon-results.md) let the same TID count
  cost 4 or 66 accesses. I test old snapshots, pending writes, rollback
  and later reads. Positive hints expire inside a transaction. PostgreSQL
  rechecks every returned row.
- [Intersection](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/run-results.md), [heap locality](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/heap-results.md) and [plan order](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/stride-results.md) gave
  8.34% fewer accesses but 5.16% more time across 28 tables. Here I
  compare two plain index scans. BitmapAnd and the cheapest plan among
  all alternatives are separate questions.

## How long is the query history?

- The [first eight calls](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/reuse-results.md) changed the remaining time from 4.496 to
  39.706 ms. The [first ten](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/cacheflip-results.md) changed the next 32 from 8.22 to
  19.92 ms. I test forced generic plans, auto mode, new sessions,
  argument order and statement lifetime. I record generic and custom
  counts per name.
- [First and repeated reads](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/resident-results.md) differed. [After a restart](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/clock-results.md) an
  earlier winner lost by a factor of 1.61. The large gains here assume
  warm data. Even khorizon starts a fresh backend on a warm database.
- [Startup work](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/tail-results.md) was easy to miss. [A 43% drop in accesses](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/snapshot/notes/quota-results.md)
  lost time in three client modes. I time replies and checks, inspect
  phases in kdiff and kmechanism, turn off instrumentation in kperf
  and add preparation and connection in khorizon.
- [LP_DEAD and compact](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/engine/signal/README.md) led to [two sessions and ten bytes](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/engine/budget/README.md).
  The smaller hint kept the earlier errors too. I cache a path choice
  without rows, TIDs or a saved snapshot, and test four and eight keys.
- [202 earlier Workbench runs](https://github.com/r314tive/postgres-btcost-lab/blob/8f353a538cac7c570c51d2e022b1b0c67e39c055/engine/dispatch/README.md) included a frequency check that
  reduced 38.56 to 25.66 µs in popular. Stale statistics missed the
  expensive switch. The 33.5% saving was over plain. In kvalid I
  rebuilt khint on clean source and also compared with PostgreSQL.

## Which runs count as new evidence?

ktrain asks whether both probes can save more than 5%. kvalid tests
the frozen rule. The equal-batch pair, leaf traces and ExecutorEnd
breakdown help explain failures without adding independent validation
cases. kheld, kfrontier and kperf use different mixes. khorizon repeats
a subset of kperf. Compare builds within a series.

Key frequencies, table weights, transaction length and client protocol
can each reverse a result. A new model needs calibration and another
test. [Report](results.md) · [References](references.md)
