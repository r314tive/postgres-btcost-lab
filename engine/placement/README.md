# What if I move just two backends?

Four clients ran the same query on unmodified PostgreSQL. Each made
240 calls, 60 of them on key 7.

I put one client and one backend on each guest CPU. Then I exchanged
the backends of C and D. In **all 576 blocks** C or D finished last.

| Last reader on the even mix | A or B | C or D |
| --- | ---: | ---: |
| Together | 48% | 52% |
| Half | 0% | 100% |
| Across | 50% | 50% |

I split ties equally. In Half there were nine, all between C and D.
A and B took 19.71 µs per call inside their loops. C and D took
70.67 µs. Here I divided each loop time by 240.

[One block](one.md) · [The six runs](tables/sides.csv) · [What I expected](sides.md)

## Time to finish the block

For the whole block I divide the parent's time by **960**. Here I
include both mixes and all four builds, on statement B. Each line
in the drawing connects a client to its own backend. The CPU numbers
rotate between clusters.

![Four pairs on the same CPUs, then two and four crossed connections](placement.svg)

Across took another 23.28 µs per completed call compared with
Together. My [95% interval](../scaling/reading.md) was 22.85 to
23.71. The migration counts were zero in all three arrangements.

With just one reader I got 15.03 µs on one CPU and 96.15 on separate
CPUs. The sum of the two processes' times waiting to run actually
**fell** from 3.42 to 0.25 µs. There was no second reader to wait for.

[Elapsed time and counters](tables/placement.csv) · [Where I ran it](../scaling/host.md)

## Who gets key 7?

I tried giving all 240 calls on key 7 to one reader. In Half on
unmodified PostgreSQL, the result depended on **which** reader.

| Busy reader | Time per completed call | Busy reader finished last |
| --- | ---: | ---: |
| A or B | 11.14 µs | 28% |
| C or D | 28.40 µs | 94% |

I rotated the busy reader within each cluster. I added the count of
last finishes after run 3. [All builds](tables/half.csv)

I repeated the [index comparison](../scaling/README.md) with the
same batch allocator on both sides. The clock includes the decision
and any work on a path I gave up. A positive change means the two
thresholds saved more when one reader had all 240 calls on key 7.

| Time saved, µs per completed call | Even | Packed | Change | 95% interval for change |
| --- | ---: | ---: | ---: | ---: |
| Together | +0.329 | +1.174 | +0.844 | +0.657 to +1.067 |
| Half | +0.918 | +0.309 | −0.609 | −0.870 to −0.333 |
| Across | −0.078 | +0.512 | +0.591 | +0.483 to +0.735 |

In Half the thresholds still saved time on both mixes. In each of
the six runs the **change** was negative in Half and positive in
Together and Across.

After run 4 I also compared Half directly with Together. The difference
was −1.453 µs, with an interval of −1.698 to −1.127.
On the original statement it was +0.169 µs. Subtracting that control
gave −1.622 µs. I used the unrounded times.

[Time saved](tables/savings.csv) · [Each run](tables/interactions.csv) · [Paired differences](tables/shifts.csv)

## When the processes could move

With six shared CPUs the two ends of a connection were on the same
CPU more often at the start of the first pair of blocks than later,
27.5% against 12.0%. The gap between last and average finish was
5.59 against 3.09 µs. Both differences had the same sign in all six
runs. These readings use kpool and kfixed as in the
[earlier check](../scaling/order.md).

[What could I predict from that?](prediction.md) · [First and later pairs](tables/order.csv) · [Differences between orders](tables/spread.csv)

I used local sockets in [one virtual machine](../scaling/host.md).
I didn't measure where the host ran the guest CPUs. I wouldn't use
these times to choose an affinity setting for another server.

## Check the records

I used eight controls and [576 timed clusters](tables/stages.csv),
70,778,880 calls. Run these from this directory with Python 3.10 or later.

```sh
python3 -B one.py
python3 -B check_place.py
python3 -B diagram.py
```

[Protocol](protocol.md) · [Workbench records](runs.tar.gz) · [Run it again](replay.md) · [One to twelve readers](../scaling/README.md)
