# Selected cases from the notebooks

These are the [original notebooks](snapshot/README.md), in Russian. Their
[manifest](snapshot/SHA256SUMS) also covers the SQL, code and results.
This page follows the questions in English. Each link goes to the
original calculation or test.

The tests ran on PostgreSQL 20devel at `9a96fa1`. In the notes, B counts buffer
accesses. A single block can count many times. A low B can still cost
more time.

## What did the planner know?

The estimate was 8.55 both times. All the `pg_stats` fields were the
same. One lookup took 5 accesses, the other 4,014. The runs differed in which
of two new keys became common after statistics collection.

- [Cost formulas](snapshot/notes/formulas.md), [estimates](snapshot/notes/model-results.md), [parameter history](snapshot/notes/price-model.md) and [review](snapshot/design-review.md)
- [Prefix selectivity](snapshot/prefix.md), [the two keys](snapshot/notes/prefix-results.md), [bound](snapshot/notes/prefix-bound.md), [positive distinct count](snapshot/notes/prefix-stress.md) and [old MCVs](snapshot/notes/prefix-engineering.md)
- [Missing wide values](snapshot/notes/wide-stats.md), [statistics budget](snapshot/notes/wide-budget.md) and [rare long values](snapshot/notes/inline-trials.md)
- [Two values](snapshot/notes/twoval.md) and [repeating ANALYZE on unchanged data](snapshot/notes/sampling.md)
- [Skew](snapshot/notes/skew-trials.md), [index size](snapshot/notes/skew-math.md) and [controls](snapshot/notes/skew-controls.md)
- [Growth without updates](snapshot/notes/growth-trials.md), [rounding](snapshot/notes/growth-rounding.md) and [two opposite errors](snapshot/notes/growth-swap.md)
- [Refresh test](snapshot/notes/refresh-design.md), [results](snapshot/notes/refresh-results.md) and [time including ANALYZE](plans.html)

## Which columns changed?

Two keys on one leaf each had 65 TIDs. One set of TIDs covered three
heap pages. The other covered 65. The queries took 4 and 66 accesses.
Intersecting two indexes brought the worse count down to 6. The plain
index scan was faster on warm data in all 18 paired comparisons.

- [Index size](snapshot/footprint.md), [long version chains](snapshot/notes/excess.md), [dead tuple estimates](snapshot/notes/pgstat-review.md) and [an update counter](snapshot/notes/counter-trials.md)
- [The two keys](snapshot/notes/horizon-results.md), [source of the extra accesses](snapshot/notes/horizon-source.md), [first read](snapshot/notes/horizon-theory.md) and [frequency](snapshot/notes/horizon-mix.md)
- [Earlier reads](snapshot/notes/cold-results.md), [order](snapshot/notes/order.md), [sharing a plan](snapshot/notes/cold-risk.md) and [why code 8 got a sequential scan](snapshot/notes/cold-mechanism.md)
- [A version penalty](snapshot/notes/seq-minimax.md), [a five-page table](snapshot/notes/seq-floor.md) and [the switch to a sequential scan](snapshot/notes/smallheap.md)
- [The second index](snapshot/notes/locality.md), [two histories](snapshot/notes/twins.md) and [bounds on loss](snapshot/notes/budgets.md)

## Can a probe guide the choice?

With `LIMIT 2`, a single candidate let the scan finish. Two results
left open the possibility of a third. In one case the probe and a
second search cost 144 accesses in place of five.

- [Reading the index at plan time](snapshot/notes/peek-results.md), [paired probes](snapshot/notes/look_pair.md), [the second TID](snapshot/notes/look-value.md) and [review](snapshot/notes/look-review.md)
- [The two candidates](snapshot/notes/budget-results.md), [SQL](snapshot/notes/budget-sql.md), [repeated id](snapshot/notes/budget-fresh.md) and [stopping](snapshot/notes/budget-theory.md)
- [What two probes cover](snapshot/notes/probe-bound.md), [work limits](snapshot/notes/metered.md) and [a second batch](snapshot/notes/pivot-results.md)
- [Pausing a scan](snapshot/notes/scan-review.md), [how often to yield](snapshot/notes/slices.md) and [two searches](snapshot/notes/schedule-bound.md)
- [One root page](snapshot/notes/quota-results.md), [work before a TID](snapshot/notes/quota-bound.md) and [page limit](snapshot/notes/quota-review.md)
- [Start-up time](snapshot/notes/tail-results.md), [a count off by one](snapshot/notes/tail-bound.md), [MCV tail](snapshot/notes/tail-review.md) and [17 TIDs](snapshot/notes/tail-tid-review.md)
- [Reusing the last choice](snapshot/notes/hint-trials.md), [a bound](snapshot/notes/hint-proof.md) and [choosing at execution](snapshot/notes/dispatch.md)

## How much work is one B-tree search?

Two indexes shared the same root separators and first leaf.
Each did 41 searches, visited 81 leaves and took 123 accesses. On the
neighbouring leaves one checked the id 40 times and the other 21,020.
In another test changing just the id took the time from 53 to 341 µs.

- [The choice in t000393](snapshot/notes/skip-cost.md), [descents and linear work](snapshot/notes/cacheflip-price.md) and [crossing a page](snapshot/notes/crossover-design.md)
- [New sizes](snapshot/notes/density-plan.md), [same root](snapshot/notes/density-results.md), [hidden groups](snapshot/notes/density-bound.md) and [19,969 comparisons](snapshot/notes/density-review.md)
- [Truncated separators](snapshot/notes/separator-model.md), [equal statistics](snapshot/notes/separator-results.md), [one separator](snapshot/notes/separator-stress.md) and [MCVs](snapshot/notes/separator-mcv.md)
- [First leaf test](snapshot/notes/first-plan.md), [40 or 21,020 checks](snapshot/notes/first-results.md), [model](snapshot/notes/first-model.md) and [review](snapshot/notes/first-review.md)
- [Combined test](snapshot/notes/jointleaf-plan.md), [position of id](snapshot/notes/jointleaf-results.md), [work on a leaf](snapshot/notes/jointleaf-model.md) and [review](snapshot/notes/jointleaf-review.md)
- [Skip scan predictions](snapshot/notes/phase-plan.md), [208 cases](snapshot/notes/phase-results.md), [rank](snapshot/notes/phase-bound.md), [high keys](snapshot/notes/phase-review.md) and [jumps](snapshot/notes/phase-jump-review.md)
- [Position of a TID](snapshot/notes/edge-results.md), [the other end](snapshot/notes/edge-bound.md) and [bounded reads](snapshot/notes/edge-review.md)
- [One page per index](snapshot/notes/batch-bound.md) and [what the ends tell us](snapshot/notes/batch-review.md)

## Which heap pages did the scan visit?

Across 28 new tables, giving the planner better information about
locality cut buffer accesses by 8.34%. Client time went up 5.16%.
In one example a bitmap and a plain scan used the same index.
Changing its price alone couldn't put the two paths in the right order.

- [The 28 tables](snapshot/notes/heap-results.md), [plain and bitmap scans](snapshot/notes/heap-review.md), [possible choices](snapshot/notes/heap-frontier.md) and [time spent](snapshot/notes/heap-attribution.md)
- [Same correlation](snapshot/notes/heap-twins.md), [runs of TIDs](snapshot/notes/runlength.md), [gaps](snapshot/notes/tid-runs.md) and [heap coverage](snapshot/notes/tid-stress.md)
- [Changing tenant](snapshot/notes/tid-results.md), [page changes](snapshot/notes/tid-fit.md), [skip scans](snapshot/notes/tid-skipfit.md) and [one slowdown](snapshot/notes/tid-outlier.md)
- [Reusing an index price](snapshot/notes/stride-results.md), [short groups](snapshot/notes/stride-bound.md), [assumptions](snapshot/notes/stride-contract.md) and [leaf steps](snapshot/notes/stride-review.md)
- [BitmapAnd](snapshot/notes/bitmap-results.md), [intersection cost](snapshot/notes/bitmap-math.md), [heap cost](snapshot/notes/bitmap-review.md) and [lossy bitmaps](snapshot/notes/tbm-review.md)
- [Intersection size](snapshot/notes/run-results.md), [the first batch](snapshot/notes/run-bound.md), [two batches](snapshot/notes/run-joint.md) and [bmshrink](snapshot/notes/run-review.md)

## How did call order affect later calls?

The first eight values of a prepared statement varied in order. On the same
next 36 calls, median client time went from 4.496 to 39.706 ms. For
another query the first ten calls changed the cost of the next 32.
The analysis treats the first call after a restart separately.

- [An unknown parameter](snapshot/pressure.md), [frequency](snapshot/notes/parameter-risk.md), [query mix](snapshot/notes/mixture.md), [review](snapshot/notes/mix-review.md) and [changing weights](snapshot/notes/robust.md)
- [Replanning one key](snapshot/notes/gate-trials.md), [a frequent value](snapshot/notes/gate-review.md) and [two generic plan errors](snapshot/notes/extreme-results.md)
- [The next 36 calls](snapshot/notes/reuse-results.md), [when to reuse](snapshot/notes/reuse-bound.md), [prepared plans](snapshot/notes/reuse-review.md) and [LabChoice](snapshot/notes/reuse-safety.md)
- [The next 32 calls](snapshot/notes/cacheflip-results.md), [argument order](snapshot/notes/cacheflip-stress.md), [auto mode](snapshot/notes/cacheflip-math.md), [staying generic](snapshot/notes/cacheflip-bound.md) and [one custom plan](snapshot/notes/cacheflip-cross.md)
- [Plan cost and history](snapshot/notes/cache-rule.md), [a single generic price](snapshot/notes/cache-floor.md), [16 heap blocks](snapshot/notes/cache-bound.md) and [residency](snapshot/notes/cache-review.md)
- [First and repeated reads](snapshot/notes/resident-results.md), [edge probes](snapshot/notes/resident-review.md), [after restart](snapshot/notes/clock-results.md), [first page](snapshot/notes/clock-bound.md), [elapsed time](snapshot/notes/clock-review.md) and [prototype review](snapshot/notes/clock-safety.md)

## Additional checks

The final 365 loads supplied 919 eligible queries. Queries on one load
share data and statistics. The preselected patch and the project patch
tied on every query in this set.

- [Holdout](snapshot/notes/holdout-spec.md), [paired results](snapshot/notes/holdout-results.md), [coverage](snapshot/notes/coverage.md) and [repeated inputs](snapshot/notes/duplicates.md)
- [Regression tests](snapshot/notes/build-review.md), [all builds](snapshot/results.md) and [conclusions](snapshot/notes/conclusion.md)
- [Run one case](replay.md) or [read the original instructions](snapshot/replay.md)

[Work on the executor](engine/README.md) · [Client timings](engine/rules/README.md)
