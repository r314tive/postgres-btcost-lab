# Did the first scan mark anything?

Two scans of key 7 each visited one leaf and returned 1,200
candidate TIDs. One marked six items dead. The other marked none.

The existing `killedsomething` flag distinguished the two. The
[compact patch](patches/compact.patch) used it and passed the first series.
[A second writer](../budget/README.md) then exposed a regression.

[Patch on PostgreSQL](compact-on-postgres.patch) · [Results](results.md) · [Pairs](results.json) · [Plans](evidence/) · [Core tests](core.tap)

## One leaf

The tests ran [PostgreSQL](https://github.com/postgres/postgres/tree/9a96fa1fb5bb237355a81ae9580365c4193bb0fe)
through unmodified [Workbench](https://github.com/r314tive/postgres-experiment-workbench/tree/165b9eded991c9604c072c9f0d8580ec822b023e).
In t002844 an old transaction held back cleanup over 1,199 updates.
It ended just before or just after the earlier lookup on the unique
code index U. In both cases it ended before planning the next query.

| Observation | Before the scan | After the scan |
| --- | ---: | ---: |
| Leaves on first U | 1 | 1 |
| Candidate TIDs | 1,200 | 1,200 |
| Heap block visits | 19 | 19 |
| New LP_DEAD marks | 6 | 0 |
| TIDs in those items | 1,199 | 0 |
| Heap visits in a later forced U | 1 | 19 |
| First U, buffer accesses | 22 | 21 |
| Key 7 with project | 8 via V | 8 via V |
| Key 7 with compact | 3 via U | 8 via V |
| Sequence, project / compact | 35 / 28 | 35 / 35 |

V is the version index. B counts buffer accesses at the plan root.
The forced scan ran after both free lookups on a separate diagnostic
build. All recorded roots had zero shared reads. The table gives no
disk latency estimate.

The [trace](patches/trace.patch) counts `_bt_readpage` calls including
revisits, candidates, attempts, `ItemIdMarkDead` calls and TIDs in the
posting lists they covered. It reads `xs_blkswitch_count` before
releasing the heap state. Posting list lengths explain how six marks
covered 1,199 TIDs. Path shape and B agreed with project for all 434
diagnostic plans. Timing runs had tracing off.

## What failed?

| Hint | Observation |
| --- | --- |
| [proxy](patches/proxy.patch) used existing counters | Four accesses could mean one marked page or two unmarked leaves. On four selected cases it switched to U incorrectly, at worst from 8 to 36. |
| [pulse](patches/pulse.patch) remembered the marked index OID | Marking key 9 and querying 7 took 22 instead of 10. With INCLUDE, 29 leaves remained despite covering 2,636 old TIDs. The cost rose from 8 to 31. |
| [guard](patches/guard.patch) also checked the update count and excluded INCLUDE and constant plans | It passed the first held-out test. The next test used DELETE and INSERT for 1,199 changes to key 7. Only key 9 appeared in the update count. Both rounds went from 10 to 22. |
| [compact](patches/compact.patch) also checked deletes and the dead tuple estimate | It declined that switch. In the last 12 fresh configurations it used 841 accesses against 876 with the earlier reads included. Ten wins, 38 ties and no losses. |

## What changed in C?

After [btkillitemsbatch](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtree.c#L409)
marks items, the patch saves the index OID, snapshot xmax and `batch->numDead`.
This takes a serial, plain equality lookup on a single-column unique
index with one candidate outside the dead list in the batch. The next
user B-tree scan clears the OID.

The patch retains the [project](../../snapshot/project.patch) restrictions in
`btcostestimate()`. A plain IndexPath with one external parameter must
match the OID and xmax. There must be no recorded deletes. Estimated
dead tuples must match both non-HOT updates and the count. The patch then drops
only the extra heap charge. Selectivity and leaf cost stay unchanged.

The three backend-local fields use 12 bytes before padding on this
build. The hint adds no buffer operations, locks, per-TID counter or
process array scan. Project's own costs remain.

With two identical histories on 7 and 9 the checks can also decline a
useful switch. Pulse won on 7 without losing on 8 in seven of 16 older
configurations. Compact tied in all 16. Even a past delete can suppress
a gain long after cleanup.

The hint contains no key. Equal xmax does not imply equal visibility.
The count covers TIDs submitted for marking. Success on one item cannot
confirm all of them. Statistics can lag or reset. Roles, lifetime and
nested scans are outside this prototype. A generic plan may outlive
the evidence.

## What did the check cost?

In [16 paired rounds](timing-protocol.md) the median difference for
compact was +0.1253 µs per call, with an interval of −0.5188 to +1.1103.
The loop included parsing, SPI, planning and EXPLAIN formatting. The
paths differed. That leaves the cost of the function itself unresolved.
The [two execution loops](results.md) used another table. Rounds on the
VM have limited independence. These results give little reason to add a scan costing 21 or 22
accesses just to get a hint.

[Protocol](protocol.md) · [First freeze](freeze.json) · [Extra access](proxy-prediction.md) · [Reinsert](reinsert-prediction.md) · [Second freeze](compact-freeze.json) · [Compact criterion](compact-protocol.md)

Checks covered fresh clusters, job order, hashes, Workbench status, prepared
transactions, forced paths, rows, loops and the two final values. The
614 runs and 4,238 plans exclude calibration and internal timing repeats.
Compact won 18 and tied 234 key comparisons. This includes repeats and
chosen counterexamples. Use fresh/compact to judge transfer. The last
confirm and stretch rounds reused project results on identical SQL.
The tested compact binary passed 243 PostgreSQL core tests.

## Reproduction

Run these from the repository root with Python 3.10 or later.

```sh
cd engine/signal
python3 -B audit.py
python3 -B report.py
python3 -B -m unittest -q
```

Apply `git apply /path/to/compact-on-postgres.patch` to clean pinned
source. The combined patch includes project. [combine.py](combine.py)
checks it against the two changes applied in order. The C files matched
the build tree. With project already applied use the [delta](patches/compact.patch).

For a fresh Linux run use the [same dependencies](../README.md#fresh-linux-replay)
and `bash engine/signal/replay.sh /path/to/postgres /path/to/workbench /new/run`
from the repository root. The stages ran individually on an isolated
VM. The wrapper records new binary hashes separately. A full run of
the wrapper from scratch remains untested. Plan checks compare nodes and index
names. Use free port 55633. The original untimed second queue also
used 55636.

[Attribution](../../README.en.md#attribution) · [PostgreSQL copyright](../../COPYRIGHT.postgresql)
