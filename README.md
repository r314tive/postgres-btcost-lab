# How much does a unique index lookup cost?

I ran this query for two account codes.

```sql
SELECT * FROM acct WHERE code = $1 AND ver = $2;
```

`code` is unique. I got one row each time.

With [v2](snapshot/v2.patch), PostgreSQL estimated the same cost for
both lookups, 8.41. Then I looked at the bitmap index scan.

| | Code 8 | Code 7 |
| --- | ---: | ---: |
| Rows from the index | 1 | 11,961 |
| Heap blocks visited | 1 | 172 |
| Shared buffer hits | 4 | 304 |

I had updated `ver` 11,960 times for code 7 while an old transaction
was open. I never changed the code.

There was another index on `(tenant, ver)`. Unmodified PostgreSQL used
it for both queries. Each took five buffer hits.

I'd save one hit on code 8 and spend another 299 on code 7. How often
would I have to look up code 7 for that to matter?

[The two plans](snapshot/records/t002854.json.gz) · [The calculation](README.en.md#how-often-do-i-look-up-code-7)

## Try it

Run these from the repository root with Python 3.10 or later.

```sh
python3 -B mix.py --case t002854
python3 -B mix.py --hot 0.02
```

The first command reads the saved plans. The second tries the same
question on 176 tables. You can change the mix in [mix.html](mix.html)
offline.

## Would I pay to check the other index?

I tried that in the executor on a smaller example with a plain index
scan. [The client test](engine/rules/README.md) includes the time spent
checking the other index, even when PostgreSQL keeps its original plan.

I ran the same 30 update histories twice. On warmed calls for code 7
in autocommit, two thresholds saved 3.39% in the [first run](engine/rules/results.md)
and 3.26% in the [repeat](engine/rules/repeat/results.md) against PostgreSQL.
A fitted table saved 2.40% and 1.71% before charging for training.
Both versions reuse memory for the B-tree batch.

I kept the number of updates at 473 and [changed the number of
matches](engine/matches/README.md) in the second index. One of four
readers got all 240 calls on code 7. In the default guest I saved
0.548 µs per completed call against unmodified PostgreSQL at 16
matches and lost 2.042 at 112. Each lookup returned one row.

With 715 updates and the [same 112 matches](engine/matches/layout/README.md),
I lost 0.282 µs when the rows occupied 29 pages and saved 0.605
when they occupied two. I changed the insert order before building
the indexes.

My patch has a [limit of 128](engine/matches/limit/README.md).
After the heap grew, it skipped the second index at 125 matches.
With more updates it skipped at 122. At 122 with polling, skipping
cost time on all six schedules.

## Which reader finishes last?

I gave one of four readers all the calls on code 7. I
[saved 0.816 µs per completed call and then lost 0.229](engine/scaling/finish.md)
when I repeated the test. I kept the batch allocator the same.

I tried again with 960 lookups on four local connections and six guest CPUs.
I gave each reader 60 calls on code 7 or gave one reader all 240.
With the same batch allocator on both sides, the thresholds saved
0.026 and 0.380 µs per completed call.

The [difference](engine/scaling/README.md) was +0.354 µs. My 95%
interval was −0.081 to +0.705. I still finished sooner with the
even mix.

Then I limited the clients and backends to four CPUs. I got a
[steadier result](engine/scaling/variation.md) when each client
shared a CPU with its backend.

![Six runs with four shared CPUs and with each client on the same CPU as its backend](engine/scaling/pairs.svg)

I [exchanged two backends](engine/placement/README.md) and left
the clients in place. The change in saving went from +0.844
to −0.609 µs per completed call. None of those processes changed
CPUs during a block.

On six guest CPUs a shuffled run and its reverse disagreed
more at four readers than at three. When I [changed the number
of CPUs](engine/masks/README.md), the increase moved to three
readers on four CPUs and two on two. I could see it with two
names for the same query on unmodified PostgreSQL.

I [kept the four connections](engine/sockets/README.md) and let
two client processes handle them. The estimates agreed more closely
on both four and six CPUs. On four CPUs the work took longer.

I also tried [the same reply without a table](engine/roundtrip/README.md).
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
QEMU used nearly six CPUs even without clients. I [traced the
wakeups](engine/wakeup/README.md) in a separate run.
I also tried [moving two low-priority loops](engine/spare/README.md).

With four readers free to run on six CPUs, the two thresholds
saved 0.42 µs on Packed at the default setting and 2.03 with
polling. I [included the decision](engine/hosts/costs.md).
Repeated estimates still differed. I then [gave each vCPU thread
one processor](engine/affinity/README.md) in Windows. At the default
idle setting, moving the four backends still cost 21.46 µs per call.

I used [six cores or three](engine/matches/cores/README.md) for
the same six threads. On Packed with polling I saved 1.253 µs per
completed call on six cores and 2.315 on three. With the choice
enabled, time to the last reply divided by 960 went from 4.777 to
9.159 µs.

I [checked the kit](engine/hosts/portable/README.md) and repeated
[the three second-index tests on Ubuntu](engine/matches/ubuntu/README.md).
I haven't run it on a [direct Linux boot](engine/hosts/portable/direct.md).
Here's how I [keep the records across a reboot](engine/hosts/rounds/README.md).

[One block on unmodified PostgreSQL](engine/placement/one.md) · [One to twelve readers](engine/scaling/README.md) · [What the choice cost](engine/rotation/README.md#what-did-the-choice-cost) · [Including training](engine/scaling/results.md#at-100-million-calls) · [Change the comparison offline](engine/scaling/readers.html)

To check the reader results offline, run
`python3 -B engine/check_readers.py` in a clean checkout.

[Experiments](engine/README.md) · [Notes](notes.md) · [Original review and patches](README.en.md#attribution) · [Reproduction](README.en.md#reproduction)
