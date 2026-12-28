# How many bytes do I need to compare the same three fields?

Ten preserve all three [compact](../signal/patches/compact.patch)
fields. The [smaller variants](variants.py) change when the hint
applies.

I count one object per PostgreSQL process. For compact I add the sizes
of the fields. For the other variants that store state, `StaticAssertDecl`
checks `sizeof(lab_slot)` at compile time. This leaves out padding
between symbols, code, existing counters and the plan cache. Saving
two bytes here need not change RSS.

## The count

On this build an [Oid](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/postgres_ext.h#L29-L40)
and a [TransactionId](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/c.h#L878) each take 32 bits.
[IndexScanBatchData](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/access/relscan.h#L199-L204)
uses an int for `numDead`. The hint keeps only positive values where
`numDead = lastItem − firstItem`.

The [batch capacity](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtree.c#L358)
is [MaxTIDsPerBTreePage](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/access/nbtree.h#L175-L188).
The difference between two valid offsets is smaller than the capacity.
The [TID layout](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/storage/itemptr.h#L26-L46)
and [page sizes](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/configure.ac#L248-L260) give a loose bound.

```text
0 < numDead < MaxTIDsPerBTreePage ≤ floor(BLCKSZ / 6)
```

Eleven bits suffice at 8 KiB and thirteen at 32 KiB.
[ten](patches/ten.patch) uses five 16-bit words. One holds the count,
two the OID and two xmax. Zero count means empty. A build check rejects
an incompatible capacity.

## When ten bytes are necessary

Suppose I need a self-contained, exact equality test for any triple.
Allow every combination of [normal OIDs](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/access/transam.h#L198),
[normal XIDs](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/access/transam.h#L27-L35) and m positive
counts. For any two different triples I can ask whether the stored one
equals the first. The answers differ, so their encodings must differ.
Including the empty slot gives

```text
N = 1 + (2^32 − 16384) × (2^32 − 3) × m
bytes = ceil(log₂(N) / 8)
```

For `1024 ≤ m ≤ 65535`, N exceeds 2^72 and fits in 80 bits. With only
OID and count the number of states is `1 + (2^32 − 16384) × m`. That
exceeds 2^40 and fits in 48 bits, so six bytes are necessary and sufficient.

This assumes independent ranges. The page bound alone cannot prove
that all states are reachable. A planner can decline a hint, consult
other information or combine states that call for the same action.
The bound is specific to the equality test.

## What survives?

| Variant | Bytes | Information retained |
| --- | ---: | --- |
| [compact](../signal/patches/compact.patch), [ten](patches/ten.patch) | 12, 10 | Full OID, xmax and number of TIDs submitted for marking |
| [eight](patches/eight.patch), [six](patches/six.patch) | 8, 6 | Full OID and count |
| [xid](patches/xid.patch) | 8 | Full OID and xmax |
| [packed](patches/packed.patch) | 4 | OIDs 16384 to 81919, counts 1 to 65535 |
| [four](patches/four.patch) | 4 | Index OID |
| [three](patches/three.patch) | 3 | OIDs 16384 to 24575, counts 1 to 2047 |
| [tiny](patches/tiny.patch) | 2 | OIDs 16384 to 16415, counts 1 to 2047 |
| [two](patches/two.patch) | 2 | Count, even across indexes |
| [one](patches/one.patch) | 1 | Whether a hint was recorded |
| [zero](patches/zero.patch) | 0 | No B-tree history. Statistics, path and current snapshot checks remain |

Packed, three and tiny subtract `FirstNormalObjectId = 16384` and check
the range on both read and write. Outside it they decline. Three and
tiny store `offset × 2048 + numDead`. Quotient and remainder recover
the fields. Dropping high bits without checking would lose identity.
Tiny covers just 32 fixed OIDs even in a database with one index.

## What is missing?

Even the full triple omits the key. Equal xmax does not imply identical
[MVCC snapshots](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/utils/snapshot.h#L153-L177).
[Generic plan reuse](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/cache/plancache.c#L1324-L1342)
may skip `btcostestimate()` altogether.

In [guards.py](guards.py), extent, horizon and lease use six, while
leasesmall uses three. They add conditions at planning or
[cache validation](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/cache/plancache.c#L996-L1009).
Charge separately for checking and replanning.
