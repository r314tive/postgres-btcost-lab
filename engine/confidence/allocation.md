# Why did ending the scan take longer?

The SPI loop got faster in cases where the libpq client got slower.
In kphase and kdiff much of the difference appeared in ExecutorEnd.
Opening V can leave U's batch allocated. Checking V for another batch
can require one more allocation.

I changed how batches get their memory and kept a build that changes
nothing else. I did not isolate libc or the hypervisor.

## What stays in the backend?

In the tested revision batchscan first looks for a free batch in the
current scan. Otherwise it allocates one contiguous region for metadata
and TIDs. The table AM releases current and pending batches at the end.
I kept that sequence, allocated with SlabContext and allowed a later
scan to reuse the free region.

- The test covers `acct_u` and `acct_ver` in applications `btmemory`
  and `btprobe`. It requires a serial batched index scan without an
  index tuple return. Sizes must match.
- An active context belongs to the owner of BTScanOpaqueData. Another
  scan cannot acquire it. On error the ordinary context hierarchy
  handles cleanup.
- After batch release and the check in index_endscan, a free context
  may move under TopMemoryContext. I retain at most two free regions
  per backend, one 48 KiB block each plus headers. Active scans can use
  more. Other sizes and excess contexts use the ordinary paths.
- Only space is reusable. This mechanism passes no index contents,
  snapshot, row or scan position to the next query. Selection builds
  have separate cost hints.
- In this version SlabStats includes fully free blocks in total_bytes
  but omits them from total_nblocks. A reading of zero active blocks
  and positive bytes in pg_backend_memory_contexts is consistent with
  free storage. RSS is separate.

## Which comparison isolates the decision?

| Build | A, btmemory | B, btprobe |
| --- | --- | --- |
| native | PostgreSQL | PostgreSQL |
| kcache | Original path | Selection |
| kpool | Reuse | Reuse |
| kplus | Reuse | Reuse and selection |

In kmechanism I repeated six kdiff queries in four rounds on all four
builds with diagnostic timers. I compared the two statement names in
one backend on key 7. A/A helps locate a difference. It cannot separate
system calls from CPU cache effects.

In kperf I disabled the executor timers. I used 12 histories on 6,000
and 16,000 rows. [SQL prefixes](tables/input-overlap.csv) show seven
first ran here. Five had already run in controls. The cases include
sparse prefixes, frequent ver, a long chain on another code and stale
statistics. See [kperf.json](kperf.json) and [allocator.py](allocator.py).
Each build had four rounds in different orders.

Comparing B and A on kplus keeps allocation fixed. Comparing kplus and
kpool on separate clusters tests that question again. Comparing kplus
with native gives the combined effect. Selection and storage can interact.

Each connection warms two statements in auto mode. For each of 16
conditions I use eight 120-call blocks in AB BA BA AB order. Key 7
receives 0, 10, 50 or 100% of calls. Methods are synchronous autocommit,
synchronous inside one transaction and pipelines of 8 or 120 per Sync.
The last three include BEGIN and COMMIT around 120 calls. Each pair gets
the same keys. The method order rotates.

That gives 15,360 timed and checked calls per cluster after warm-up.
The client waits for all results. For a pipeline, dividing by block
length measures throughput. A particular reply may take longer.

kpoolcheck and kplusassert repeat 24 klimitchecks programs. kpoolerror
covers 96 caught expression errors, rescans and three live cursors.
I close one cursor and roll back to a savepoint with two remaining.
I check free contexts after errors and rollback. kperftest checks four
cases under assertions. I exclude assertion timings.

The patch applies to this source revision and lab workload. I have yet
to test sustained loads, many concurrent connections or other allocators.

## A fresh statement

In khorizon I chose eight kperf histories before measurement. Each arm,
key and lifetime gets a new backend. I make 1, 5, 6, 16, 64 or 256
calls with fixed parameters and no previous access to acct from that
connection. Other clients have warmed the data.

- One mode waits for every autocommitted call. The other uses a single
  explicit transaction, one pipeline and one Sync at the end.
- I time PQprepare, all calls through receipt and checking of rows, and
  DEALLOCATE ALL through acknowledgement. The sum includes planning
  work done at bind time in auto mode.
- I also record PQconnectdb separately and show a second total with it
  included. Checking cluster identity and reading plan counts are outside
  the timer. Reading counters may affect the following DEALLOCATE.
  I exclude socket close.
- Four builds, four rounds, four connections per condition in ABBA
  order. Reuse lasts only for the life of one connection.
- I record actual generic and custom plan counts and resample paired
  rounds 1,200 times for fixed histories. Different connections supply
  adjacent points. A change of sign leaves the exact crossing unknown.
