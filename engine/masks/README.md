# Why four readers?

With six guest CPUs I saw more variation when I went from three
readers to four. I tried the same test with fewer CPUs available.
The increase moved to three readers on four CPUs and two on two.

Each reader had a local client and a PostgreSQL backend. At four
readers I had eight processes sharing six CPUs. Some could be
asleep while others ran.

![Time waiting to run and disagreement between orders at one to four readers on two, four and six CPUs](boundary.svg)

## Time waiting to run

I used unmodified PostgreSQL and summed the time the clients and
backends spent waiting to run. I divided by 960 completed calls.
After the [first test](../scaling/README.md) I chose 2 µs as a
line between the readings at three and four readers.

| CPUs | First reader count above 2 µs | One fewer reader, µs | At that count, µs |
| ---: | ---: | ---: | ---: |
| 2 | 2 | 0.33 | 8.85 |
| 4 | 3 | 0.28 | 15.48 |
| 6 | 4 | 0.37 | 11.86 |

The [prediction](protocol.md) held in all six runs for each set
of CPUs. On six CPUs, elapsed time **fell** from 36.21 to 28.11 µs
per completed call as I went from three readers to four. The time
waiting to run can overlap across processes.

[All counts and runs](tables/stock.csv) · [Paired changes](tables/boundaries.csv)

## How far apart were the two answers?

I moved all 240 calls on key 7 from an even split to one reader.
I measured how much that changed the time saved by choosing an
index. I did this twice per history, once in a shuffled schedule
and once in its reverse. I took the absolute difference between
the two answers before averaging over the twelve histories.

| CPUs | Readers | Increase in disagreement, µs/call | 95% interval | Same step with two more CPUs |
| ---: | --- | ---: | ---: | ---: |
| 2 | 1 to 2 | +13.53 | +11.07 to +15.27 | −1.43 |
| 4 | 2 to 3 | +3.52 | +2.79 to +4.28 | −0.16 |
| 6 | 3 to 4 | +1.10 | +0.96 to +1.24 | |

The increase in the third column held in all six runs on each row.
With two more CPUs available I got less disagreement on average
after adding the same reader. I had no eight-CPU run.

[What I expected](spread.md) · [Each run](tables/spread.csv) · [Intervals](../scaling/reading.md)

## Two names for the same query

After run 1 I repeated the calculation on the unmodified server
alone. I compared two names for the same prepared query on each
connection. Both plans used the unique index on code. Here is the
increase in disagreement in µs per completed call.

| CPUs | Readers | Run 1 | Mean of runs 2 to 6 | Increases in those five runs |
| ---: | --- | ---: | ---: | ---: |
| 2 | 1 to 2 | +7.97 | +11.41 | 5 |
| 4 | 2 to 3 | +1.23 | +1.66 | 5 |
| 6 | 3 to 4 | +1.16 | +0.74 | 4 |

In run 3 on six CPUs it fell by 0.37 µs. The [means](tables/same.csv)
went up on all three steps. I could see the change in variation
without any code for choosing an index.

## What did I save?

I kept the same batch allocator on both builds. The time includes
the choice and any work on a path I gave up. With four readers on
six CPUs I saved 0.144 µs per completed call on Even and 0.619 on
Packed. The difference was +0.475 µs, with an interval of +0.006
to +0.963.

There is a problem with reading too much into that interval. At
**one** reader the key sequences on Even and Packed are identical.
They run on different connections. I still got +0.597 µs, with an
interval of +0.144 to +1.116. I got +0.574 on the original scan.

After the run I subtracted the time for the original scan inside
each cluster before comparing the two builds.

| Six CPUs, µs per call | Before subtraction | After | 95% interval after |
| --- | ---: | ---: | ---: |
| One reader | +0.597 | +0.023 | −0.325 to +0.396 |
| Four readers | +0.475 | +0.442 | −0.029 to +0.898 |

These are separate checks on the [original question](../scaling/README.md).
I used two mixes here and four in the original run.

[Both statements](tables/interactions.csv) · [After subtraction](tables/adjusted.csv) · [The same CPUs with fixed pairs](../placement/README.md) · [Four connections with fewer clients](../sockets/README.md)

## Check the records

I used six control clusters and [432 timed clusters](tables/stages.csv),
79,626,240 calls. Run these here with Python 3.10 or later.

```sh
python3 -B check_masks.py
python3 -B boundary.py
```

[Protocol](protocol.md) · [Workbench records](runs.tar.gz) · [Run it again](replay.md) · [The machine](../scaling/host.md)
