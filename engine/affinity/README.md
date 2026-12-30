# Which CPUs can run the guest threads?

I gave six QEMU threads the same six logical processors in
Windows. Then I gave each thread one of those processors.

I expected the saving from choosing an index to be easier to
repeat with four readers. I got closer estimates on four of
six schedules. At **three readers** I got worse agreement
on all six.

| Allowed processors per vCPU thread | Any | Set | Pin |
| --- | ---: | ---: | ---: |
| Number | 32 | 6 | 1 |
| Disagreement at three readers, µs | 0.564 | 0.547 | 1.224 |
| At four readers | 2.415 | 2.329 | 1.985 |
| At four, original path on both builds | 2.217 | 2.054 | 1.872 |

![Six schedules. The estimates at four readers overlap. Moving all four backends still costs about 21 microseconds per completed call.](threads.svg)

[Plan](plan.md) · [All six schedules](tables/estimates.csv) · [What I changed](method.md)

## Two runs in opposite orders

I let the clients and backends use any of six CPUs in Linux.
I spread 240 calls on key 7 evenly (Even) or gave them all to one
reader (Packed).
I measured how much this changed the saving from the two
thresholds. I kept the batch allocator the same.

I [compared the two answers](../hosts/reading.md#scatter) from a
shuffled order and its reverse. The table shows the mean absolute
difference over twelve update histories and six schedules.

At four readers Set minus Pin was **+0.344 µs** per completed call
(95% interval −0.175 to +0.849). At three it was −0.677
(−0.995 to −0.455). At four against unmodified PostgreSQL I got
+0.049 (−0.287 to +0.385).
[Changing the baseline](references.md)

## Moving the backends

I put each of four clients on the same guest CPU as its backend.
Then I moved every backend to the next CPU. I used unmodified
PostgreSQL and the even mix.

| µs per completed call | Any | Set | Pin |
| --- | ---: | ---: | ---: |
| Together | 5.682 | 4.053 | 4.061 |
| Across | 26.708 | 25.710 | 25.517 |
| Difference | 21.026 | 21.657 | 21.455 |
| Difference with one client | 84.646 | 75.447 | 74.619 |
| Difference with pgbench SELECT 1 | 73.876 | 65.079 | 64.758 |

On Pin the four-reader gap was positive in all six boots. I got
21.455 µs on average (95% interval 21.134 to 21.757). The earlier
[change in guest idle behaviour](../hosts/README.md)
had a much larger effect on this gap. These are all WHPX guests.
I haven't measured the gap on a [direct Linux boot](../hosts/portable/direct.md).

## Did I save time?

With four readers back on six shared guest CPUs I measured the time
to the last reply and divided by 960. The times include the decision,
discarded work and any fallback.

| µs per completed call | Any | Set | Pin |
| --- | ---: | ---: | ---: |
| Packed, unmodified PostgreSQL | 30.945 | 27.374 | 26.471 |
| Packed, two thresholds | 30.523 | 26.944 | 26.204 |
| Packed, saved against unmodified | +0.423 | +0.429 | +0.267 |
| Packed, same allocator | +0.372 | +0.399 | +0.395 |
| Even, saved against unmodified | +0.099 | −0.172 | +0.008 |

On Packed both servers finished sooner on Pin than Set on all six
schedules. Against unmodified PostgreSQL I saved time in six boots
on Any, six on Set and four on Pin. On Pin I got
[1.01%](tables/percent.csv) (−0.52% to +2.55%).

I also [replayed a recorded choice](../hosts/costs.md#if-i-knew-the-path)
on a separate build. I kept all four rotations.

| Packed, µs per completed call | Any | Set | Pin |
| --- | ---: | ---: | ---: |
| Saved with the answer recorded | +1.422 | +0.817 | +0.915 |
| Extra time to choose | 0.833 | 0.432 | 0.484 |
| Saved after choosing | +0.589 | +0.385 | +0.431 |
| Same choice in both arms | +0.031 | +0.018 | −0.104 |
| Saved on one connection without the diagnostic | +0.656 | +0.431 | +0.405 |

One bootstrap draw uses six schedules with replacement and keeps
each triplet together. I used all 46,656 draws. I started a fresh
guest for each setting and schedule. The three control boots are
separate. [Run times and checks](method.md#what-the-counters-cover)

To check the 637,009,920 Workbench calls and the plot from a
checkout, run these commands from `engine/affinity`.

```sh
python3 -B check_host.py
python3 -B references.py
python3 -B figure.py
```
