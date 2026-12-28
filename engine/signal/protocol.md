# Which signal separates the two release histories?

Scope is the two histories of t002844, the six development cells and synthetic checks at the same PostgreSQL revision, 8 KiB. No claim about every B-tree, production latency or global optimality. B is the root count of shared and local buffer hits and reads. Pair automatic paths on key 7 then key 8. Count a prior lookup once on both sides, preserve later forced controls separately. Never manufacture a paid probe to obtain a free hint.

## Development before the freeze

- Instrument the existing project baseline to count leaf visits, matching TIDs, TIDs submitted for killing, actual LP_DEAD marks, TIDs represented by those marks, batches that set hints and heap block transitions. Run the same SQL on project, trace, seen and pulse in two mirrored rounds. Require trace to preserve B and node shapes on all six paths and the prior where present.
- Pulse publishes the index OID after a successful hint update. It distinguishes the two original histories. It also underprices an unvisited key after a probe of another equally updated key and a wide INCLUDE index. Both are development discoveries. Reject pulse.
- Guard uses the existing numDead on the successful batch, the index OID and the MVCC snapshot xmax. No per-item counter. Require one remaining candidate in that batch, a simple non-covering unique index, full coverage of the available non-HOT update count and one ordinary unparameterized IndexPath with an external Param. Preserve the existing leaf price. This deliberately sacrifices coverage, including custom plans. Test the six development cells twice against project. Separately replay 20 historical cells with and without a paid prior U on key 7.

## Freeze and test

Freeze the generator, patches, compiled binaries, SQL and order before executing 16 new parameter sets, each with a before and after release treatment. One execution per cell and build. Four update bands, two generic plain draws plus one custom and one INCLUDE control per band. Use the same transaction boundaries in both arms. Check the prepared transaction count immediately before the prior and immediately before the measured query.

For guard require strictly lower hot B on t002844 when released before the prior in both rounds, no higher B on either automatic query in any paired cell, no greater total B including the prior, and at least one hot improvement on a new history. No benefit if the planner never changes its choice. Report the cost of abstention. A later holdout failure remains a failure after tuning. Parameter sets belong to one synthetic family.

Measure overhead separately on fresh clusters in paired orders. Compare matched unchanged paths and report per-call deltas and uncertainty. This tests an engineering trade-off. Counting bytes or observing a zero median in a VM cannot establish a universal cheapest implementation.
