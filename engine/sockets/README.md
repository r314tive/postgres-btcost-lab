# Can I keep four connections?

I kept four connections, four backends and the same 960 calls.
Instead of four client processes, I let two processes handle two
sockets each. I used the same [poll loop](poll.c) in both cases.

On six guest CPUs the time waiting to run fell from 13.787 to
0.655 µs per completed call. The time to finish the block fell
by just 0.416 µs per call. On four CPUs I got less waiting and
a **longer** time to finish.

![Wait to run, disagreement and elapsed time with one, two or four clients on the same four connections](clients.svg)

## What changed when I took two clients out?

For the times I used unmodified PostgreSQL and averaged Even and
Packed. I gave each connection 60 calls on key 7 or gave one
connection all 240. I kept one outstanding request at most per
connection. Each client checked the returned row before sending
the next request on that socket.

| Two clients minus four, µs per call | Six CPUs | Four CPUs |
| --- | ---: | ---: |
| Sum of time waiting to run | −13.132 | −6.623 |
| Sum of client CPU time | +2.564 | +3.249 |
| Sum of backend CPU time | +0.987 | +1.885 |
| Last finish minus average finish | −1.708 | −1.369 |
| Elapsed time | −0.416 | +2.335 |

The process times can overlap. They don't add up to elapsed time.
On six CPUs the two clients finished sooner in five of six runs.
The [interval](../scaling/reading.md) for the change was −0.700
to −0.073. On four CPUs they took longer in all six runs, +1.582
to +3.122. The time waiting to run with two clients was 22.601 µs
on four CPUs. The [2 µs check](protocol.md) held in each run.

[All clocks](tables/rates.csv) · [Unmodified PostgreSQL](tables/stock.csv) · [Paired changes](tables/changes.csv)

## How far apart were the two estimates?

I measured how much moving the calls to one reader changed the
saving from choosing an index. I used kpool and kfixed, with the
same batch allocator. For each history and run I took the absolute
difference between that estimate in a shuffled order and in its
reverse. I averaged those differences.

| CPUs | Four clients | Two clients | Change | 95% interval |
| ---: | ---: | ---: | ---: | ---: |
| 6 | 2.016 | 0.738 | −1.278 | −1.636 to −0.914 |
| 4 | 5.030 | 1.415 | −3.615 | −4.548 to −2.400 |

The disagreement fell in all six runs on both CPU sets. When I
compared [two names for the same query](../masks/README.md#two-names-for-the-same-query)
on unmodified PostgreSQL, it fell by 0.678 and 2.030 µs. It fell
in all six runs there too.

On six CPUs I got the least waiting with one client and the least
disagreement with two. These aren't interchangeable measurements.

[All four comparisons](tables/interactions.csv) · [What I expected](protocol.md)

## Did I save time?

I started with four blocking clients on unmodified PostgreSQL.
First I switched to two polling clients on the same server build.
Then I tried [the thresholds and batch reuse](../rules/README.md)
with those two clients. The clock includes polling, checking
the results, choosing the index and falling back. Positive means
time saved, in µs per completed call.

| CPUs | Mix | Client change | Server change | Both | 95% interval for both |
| ---: | --- | ---: | ---: | ---: | ---: |
| 6 | Even | +0.367 | −0.032 | +0.335 | −0.006 to +0.696 |
| 6 | Packed | +0.772 | +0.433 | +1.205 | +0.900 to +1.442 |
| 4 | Even | −2.930 | +0.007 | −2.923 | −3.517 to −2.356 |
| 4 | Packed | −1.730 | +0.452 | −1.278 | −1.848 to −0.804 |

On six CPUs with Packed I went from 32.504 to 31.299 µs, a saving
of 3.71%. On four CPUs I went from 32.071 to 33.350, a loss of
3.99%. In both cases I saved time by changing the server once I
had changed the client.

Keeping the batch allocator fixed, the choice alone saved 0.370 µs
on Packed and cost 0.091 on Even with two clients on six CPUs.
With the original four blocking clients the estimates were +0.572
and +0.107. These are separate runs from the [width test](../scaling/README.md).

[Holding the client fixed](tables/savings.csv) · [Against the original pair of programs](tables/combined.csv) · [Four connections with pgbench](threads.md)

## Check the records

I used six controls and [432 timed clusters](tables/stages.csv),
53,084,160 calls. Run these here with Python 3.10 or later.

```sh
python3 -B check_sockets.py
python3 -B clients.py
python3 -B check_threads.py
```

[Protocol](protocol.md) · [Workbench records](runs.tar.gz) · [Run it again](replay.md) · [The machine](../scaling/host.md)
