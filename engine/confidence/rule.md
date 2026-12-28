# Which index does the client get?

[kcache](patches/kcache.patch) and [kplus](patches/kplus.patch) choose
the same path. The latter also changes [batch storage](allocation.md).
[kpool](patches/kpool.patch) changes storage alone.

## Planning

I limited the prototype to application `btprobe` and a prepared lookup
on one lab heap with two indexes.

```sql
SELECT * FROM acct WHERE code = $1 AND ver = $2;
```

PostgreSQL must already have chosen a plain index scan on the unique
U(code). I leave other plans alone, including custom plans in auto mode.

I require `pg_statistic.stadistinct = 1` on tenant. I save the frequent
values of ver with estimates above 128 rows. The planner builds a possible
scan of V(tenant, ver). The preparation tests and khorizon include this
planning work. The warmed calls use the existing plan.

## Execution

1. A matching positive hint starts a fresh scan on V. Otherwise read
   the first batch from U and count its physical tuple identifiers.
2. Keep U below 640 TIDs, on a frequent ver or on a current negative
   hint for this V and ver.
3. Try V. Each primitive scan start and each attempt to move to a
   neighbouring leaf uses one of four steps. The fitted table accepts
   1 to 16 TIDs in V for 640 to 895 in U. At 896 or more in U it
   accepts 1 to 128 in V.
4. Check that V ended in one batch. If another batch exists, proof is
   missing or the budget runs out, close V before returning a row and
   resume the buffered U scan. A stopped probe cannot establish an
   empty result.
5. On success remove the limit, end U and continue with the open V.
   PostgreSQL checks visibility and remaining predicates. Time already
   spent checking either path stays in the measurement.

The four positive slots are transaction local. They require a stronger
initial signal including at least 896 TIDs in U, at most 16 in V and
at most two primitive V searches. I allow up to seven reuses and check
the indexes, parameters, xmin, xmax, curcid and transaction completion
counter. This predicts cost. No row or visibility result is cached.
A negative hint can skip 31 eligible rechecks of a V index and ver.
It can survive a transaction boundary in the same backend.

## What is in the difference?

| Compared with unmodified PostgreSQL | Change |
| --- | --- |
| kcache | Selection with the original allocator |
| kpool | Batch storage with the original plan |
| kplus | Both changes |

Compare kplus with kpool to hold the allocator fixed. Two statement
names on kplus also let me compare selection on and off in one session.
Changing application name before each block is outside the timer.
Parameter access, the decision, U and V work, fallback, returning the row
and ending the scans are inside it.

kperf and khorizon used a local socket. Memory allocation, network,
physical reads and concurrent clients can change the size or sign of
the result. The [next test](../rules/README.md) holds storage constant
across three decision rules.
