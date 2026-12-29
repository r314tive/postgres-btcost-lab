# What changed at four readers?

With three readers I got +0.346 µs per completed call. With four
I got +0.354. That is how much more I saved with the two thresholds
when I concentrated the calls on key 7.

When I reversed the run order, the two answers were further
apart at four readers.

| Readers | Change in saving | Difference between orders | Same comparison on the original scan |
| ---: | ---: | ---: | ---: |
| 1 | −0.072 | 1.76 | 1.81 |
| 2 | +0.361 | 0.63 | 0.66 |
| 3 | +0.346 | 0.64 | 0.57 |
| 4 | +0.354 | 2.44 | 1.97 |
| 6 | −0.141 | 4.11 | 3.51 |
| 8 | +0.012 | 2.52 | 3.09 |
| 12 | +0.184 | 2.16 | 2.51 |

I ran each history twice per epoch, once in a shuffled schedule
and once in reverse. Each time I subtracted the saving on Even
from the saving on Packed. I took the absolute difference between
the two answers **before** averaging over histories and epochs.
The last column does this on A, where both builds keep the same
plan. At one reader even the two key sequences are identical.

From three to four readers the difference between orders grew
in all six epochs. The increase was 1.80 µs on B with a
[95% interval](reading.md) of 1.45 to 2.30. On A it was 1.40
with an interval of 1.08 to 1.75. I added these comparisons
after seeing the [width results](README.md).

## Which clock moved?

I gave four readers four guest CPUs. For each block I split the
[time to the last reply](protocol.md#the-earlier-runs) into the
average time inside the loops, the gap between last and average
finish, and two small terms for release and collection.

Below are the contributions to the change in saving. The first
two columns share the CPUs. In the next two each client shares a
CPU with its own backend. The release and collection terms together
were under 0.01 µs in absolute value in every row for both layouts.

| Run | Shared, loops | Shared, gap | Paired, loops | Paired, gap |
| ---: | ---: | ---: | ---: | ---: |
| 1 | +1.354 | +0.565 | −0.079 | +0.914 |
| 2 | −0.057 | +0.175 | −0.005 | +0.912 |
| 3 | −2.531 | +1.075 | −0.048 | +0.904 |
| 4 | −2.973 | +1.520 | −0.077 | +0.923 |
| 5 | −0.015 | +0.759 | −0.048 | +0.908 |
| 6 | +2.565 | +0.388 | −0.134 | +0.929 |

The gap contributed a positive amount every time. In runs 3 and
4 the average loop time changed enough to reverse the sign on
the shared CPUs. Loop time includes waiting for the server.

With fixed pairs the difference between orders fell from 7.35 to
0.27 µs. The paired change was −7.08 µs with an interval of
−8.12 to −6.12. I could see this drop on A too, from 7.12 to 0.31.
The [change in the mean](results.md#the-last-reply) was much less clear.

[Times by run](tables/epoch_rows.csv) · [Both orders](tables/spread.csv) · [Matched changes](tables/spread_changes.csv) · [The first pair](first.md) · [The reader on key 7](finish.md)
