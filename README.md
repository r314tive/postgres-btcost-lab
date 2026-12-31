# How much does a unique index lookup cost?

The same query runs for two account codes.

```sql
SELECT * FROM acct WHERE code = $1 AND ver = $2;
```

`code` is unique. Each lookup returned one row.

With [v2](snapshot/v2.patch), PostgreSQL estimated the same cost for
both lookups, 8.41. The bitmap index scans tell a different story.

| | Code 8 | Code 7 |
| --- | ---: | ---: |
| Rows from the index | 1 | 11,961 |
| Heap blocks visited | 1 | 172 |
| Shared buffer hits | 4 | 304 |

For code 7, 11,960 updates changed `ver` while an old transaction
remained open. The code itself never changed.

Unmodified PostgreSQL used another index on `(tenant, ver)` for both
queries. Each took five buffer hits.

That makes the bitmap plan one hit cheaper for code 8 and 299 hits more
expensive for code 7. How often does code 7 have to appear before
the extra hits outweigh the savings?

[The two plans](snapshot/records/t002854.json.gz) · [The calculation](README.en.md#how-often-is-code-7-requested)

## Try it

Run these from the repository root with Python 3.10 or later.

```sh
python3 -B mix.py --case t002854
python3 -B mix.py --hot 0.02
```

The first command reads the saved plans. The second tries the same
question on 176 tables. You can change the mix in [mix.html](mix.html)
offline.

## Is it worth checking the other index?

A smaller experiment tested this choice in the executor with a plain
index scan. [The client test](engine/rules/README.md) includes time spent
checking the other index, even when PostgreSQL keeps its original plan.

Both runs used the same 30 update histories. On warmed calls for code 7
in autocommit, two thresholds saved 3.39% in the [first run](engine/rules/results.md)
and 3.26% in the [repeat](engine/rules/repeat/results.md) against PostgreSQL.
A fitted table saved 2.40% and 1.71% before charging for training.
Both versions reuse memory for the B-tree batch.

The next test held the update count at 473 and [varied the number of
matches](engine/matches/README.md) in the second index. One of four
readers handled all 240 calls on code 7. In the default guest, the patch
saved 0.548 µs per completed call at 16 matches and cost an extra
2.042 µs at 112 compared with unmodified PostgreSQL. Each lookup
returned one row.

With 715 updates and the [same 112 matches](engine/matches/layout/README.md),
the result depended on the insertion order before index creation.
The patch cost an extra 0.282 µs per call when the rows occupied 29 pages
and saved 0.605 µs when they occupied two.

The patch has a [limit of 128](engine/matches/limit/README.md).
After the heap grew, it skipped the second index at 125 matches.
With more updates it skipped at 122. At 122 with polling, skipping
cost time on all six schedules.

## Which reader finishes last?

One of four readers handled all the calls on code 7. The patch
[saved 0.816 µs per completed call in one run and cost an extra 0.229 µs in the repeat](engine/scaling/finish.md).
Both runs used the same batch allocator.

The next test used 960 lookups on four local connections and six guest CPUs.
Each reader handled 60 calls on code 7 in the even mix. In the other mix,
one reader handled all 240. With the same batch allocator on both sides,
the thresholds saved 0.026 and 0.380 µs per completed call, respectively.

The [difference](engine/scaling/README.md) was +0.354 µs, with a 95%
interval from −0.081 to +0.705. The even mix still finished sooner.

With clients and backends limited to four CPUs, the results were
[steadier](engine/scaling/variation.md) when each client shared a CPU
with its backend.

![Six runs with four shared CPUs and with each client on the same CPU as its backend](engine/scaling/pairs.svg)

[Swapping two backends](engine/placement/README.md) while keeping
the clients in place shifted the change in savings from +0.844
to −0.609 µs per completed call. None of those processes changed
CPUs during a block.

On six guest CPUs a shuffled run and its reverse disagreed
more at four readers than at three. With [fewer CPUs](engine/masks/README.md),
the increase moved to three readers on four CPUs and two on two.
The same pattern appeared with two names for the same query on
unmodified PostgreSQL.

When two client processes handled [all four connections](engine/sockets/README.md),
the estimates agreed more closely on both four and six CPUs. On four
CPUs the work took longer.

Another test used [the same reply without a table](engine/roundtrip/README.md).
On this guest even [SELECT 1 with pgbench](engine/roundtrip/pgbench.md)
took 7.61 µs on the same CPU as the server and 84.21 on another.
You can try that part with [one file](engine/roundtrip/pgbench.py).
With [four connections](engine/sockets/threads.md), two pgbench
threads took longer than four in all six runs at 10,000 calls
per connection.

## How much changes if a guest CPU stays awake?

Moving four backends away from their clients added 21.25 µs per
completed call on unmodified PostgreSQL. With `idle=poll` in the
[same Linux guest](engine/hosts/README.md) it added 3.15 µs.
QEMU used nearly six CPUs even without clients. Separate runs
[traced wakeups](engine/wakeup/README.md) and tested the effect of
[moving two low-priority loops](engine/spare/README.md).

With four readers free to run on six CPUs, the two thresholds
saved 0.42 µs on Packed at the default setting and 2.03 with
polling. These figures [include the cost of the decision](engine/hosts/costs.md).
Repeated estimates still differed. Even after [pinning each vCPU thread
to one processor](engine/affinity/README.md) in Windows, moving the four
backends at the default idle setting still cost 21.46 µs per call.

The same six threads ran on [six cores or three](engine/matches/cores/README.md).
On Packed with polling, the patch saved 1.253 µs per completed call on six
cores and 2.315 on three. With the choice enabled, time to the last reply
divided by 960 went from 4.777 to 9.159 µs.

The Ubuntu runs covered [the portable kit](engine/hosts/portable/README.md)
and [the three second-index tests](engine/matches/ubuntu/README.md).
A [direct Linux boot](engine/hosts/portable/direct.md) remains untested.
The [reboot procedure](engine/hosts/rounds/README.md) explains how to preserve the records.

[One block on unmodified PostgreSQL](engine/placement/one.md) · [One to twelve readers](engine/scaling/README.md) · [What the choice cost](engine/rotation/README.md#what-did-the-choice-cost) · [Including training](engine/scaling/results.md#at-100-million-calls) · [Change the comparison offline](engine/scaling/readers.html)

To check the reader results offline, run
`python3 -B engine/check_readers.py` in a clean checkout.

[Experiments](engine/README.md) · [Notes](notes.md) · [Original review and patches](README.en.md#attribution) · [Reproduction](README.en.md#reproduction)

AI tools were used extensively in experiment design, implementation, analysis and documentation. Experimental data and reproduction instructions are provided for independent verification.
