# What did the choice cost?

I timed a local client from release to the last reply. It checks all
four fields. The clock includes looking at the second index, sometimes
only to keep the original plan. All figures below are per completed
call with four readers. This is time to finish a block divided by
the number of calls. Individual requests overlap.

On warmed statements the workers are connected before the block.
They set `application_name` to select the test arm and prepare
the keys before release. I timed every lookup, including the
decision inside PostgreSQL. There is no separate client query
to decide which index to use.

## Warmed statements

| Time saved, µs | Even | Packed |
| --- | ---: | ---: |
| Batch reuse alone against PostgreSQL | −0.080 | −0.039 |
| Two thresholds against batch reuse | +0.026 | +0.380 |
| Both changes against PostgreSQL | −0.054 | +0.341 |

With the same allocator on both sides, the interval for the saving
was −0.185 to +0.231 on Even and −0.051 to +0.811 on Packed.
Against PostgreSQL it was −0.252 to +0.102 and +0.005 to +0.703.
These are different comparisons. The [primary one](protocol.md)
asks whether moving the calls changed the saving.

I also ran two statements on the same connection. One used the
original plan and the other could choose. On key 7 alone the choice
saved 0.847 µs. On key 8 alone I kept the original scan and lost
0.248 µs. That loss includes any effect of the wrapper on the scan.

[Across builds](tables/comparisons.csv) · [Within a cluster](tables/within.csv) · [What if I knew the path?](../price/README.md) · [After rotating the order](../rotation/README.md#what-did-the-choice-cost)

## How many readers?

I compared the build with both changes against unmodified
PostgreSQL on six shared guest CPUs. I used the same
960 calls at every reader count. The entries are µs saved per
completed call, including the decision.

| Readers | Even | 95% interval | Packed | 95% interval |
| ---: | ---: | ---: | ---: | ---: |
| 1 | −0.194 | −0.616 to +0.403 | −0.255 | −0.684 to +0.263 |
| 2 | −0.103 | −0.220 to +0.034 | +0.265 | +0.104 to +0.439 |
| 3 | −0.014 | −0.087 to +0.058 | +0.265 | +0.170 to +0.355 |
| 4 | −0.054 | −0.252 to +0.102 | +0.341 | +0.005 to +0.703 |
| 6 | +0.340 | −0.011 to +0.612 | +0.361 | −0.243 to +0.892 |
| 8 | +0.249 | −0.060 to +0.471 | +0.143 | −0.401 to +0.678 |
| 12 | −0.012 | −0.383 to +0.356 | +0.179 | −0.217 to +0.553 |

At three readers I saved 0.265 µs on Packed. At four I got
0.341 with a wider interval. At six I got 0.361 and the interval
included a loss. These are averages over the [same twelve
histories](tables/histories.csv). The [intervals](reading.md)
resample runs, without any adjustment for multiple comparisons.

## New connections

Each reader connects, prepares one statement, makes 240 calls,
deallocates the statement and disconnects. All of that is on the
clock. The client processes have already started.

| Time saved, µs | Even | Packed |
| --- | ---: | ---: |
| Batch reuse alone against PostgreSQL | +0.837 | +0.853 |
| Two thresholds against batch reuse | −0.350 | +0.315 |
| Both changes against PostgreSQL | +0.487 | +1.168 |

The allocator accounts for most of the saving on Packed. I wouldn't
subtract the warmed times to price a connection. These blocks start
with a different set of processes and plans. Each warm reader kept
one connection per mix.

## At 100 million calls

Here I compare each build with unmodified PostgreSQL on warmed
statements. I use the measured rates throughout. A positive entry
means less time for the same work.

| Seconds saved | Even | Packed |
| --- | ---: | ---: |
| Two thresholds | −5.41 | +34.11 |
| Confidence table, before training cost | +6.36 | +28.86 |
| Confidence table, after training cost | −350.76 | −328.25 |
| Linear estimate, after training cost | −359.06 | −326.73 |

I charged the [earlier run and fit](../confidence/tables/training-cost.json)
once, 357.12 s for the table and a further 0.046 s for the linear
estimate. The table on Packed would need about 1.24 billion calls to
cover training at this rate. If the table is already fitted, use
the row before that charge. I chose the thresholds after earlier
experiments. There is no training run to repeat for them.

At 100 million calls neither fitted rule covered the charge
in any of the [seven reader counts](tables/comparisons.csv)
on Even or Packed. Each projection starts from scratch.

I didn't charge for writing the code, building PostgreSQL or
running this study. [The 1,872 timed clusters](tables/stages.csv)
took 9,869 s in total, including 7,941 s on the block clocks. Reading
the counters took a separate 13 s inside the cluster time.

## The last reply

At four readers on six shared CPUs I split the +0.354 µs change
in saving into [four parts](tables/epoch_rows.csv). The gap between
last and average finish contributed +0.306. The average time inside
the loops contributed +0.048. Release and reply collection together
contributed less than 0.001. Those are means. In the
[individual runs](variation.md) both the loops and the gap moved.

On Packed the reader with key 7 finished last in 85% of the blocks
with batch reuse and 81% with the thresholds. With each pair of
processes on one CPU the figures were 94% and 95%.

I ran a separate test with just the two mixes. Here D is the change
in saving from moving key 7. The last column is the mean absolute
difference in D between the two orders within a history and run.

| Four readers, µs per completed call | D | 95% interval | Difference between orders |
| --- | ---: | ---: | ---: |
| Six shared CPUs | +0.212 | +0.015 to +0.410 | 2.34 |
| Four shared CPUs | +0.469 | −0.828 to +1.765 | 7.35 |
| One CPU per connection | +0.850 | +0.822 to +0.878 | 0.27 |
| Two shared CPUs | +0.864 | −0.342 to +2.058 | 6.71 |
| Six CPUs, 3,840 calls | +0.417 | +0.146 to +0.682 | 1.82 |
| Six CPUs, no scheduler readings | +0.315 | +0.028 to +0.597 | 2.14 |

With a CPU per connection the change in saving was steadier. Its
difference from four shared CPUs was +0.381 µs with an interval of
−0.928 to +1.690. Longer blocks and turning off the scheduler
readings also left room for a change in either direction compared
with six shared CPUs.

I checked total time separately. With the same four CPUs I got
23.203 µs when shared and 5.266 µs for fixed pairs. The fixed pairs
finished sooner in all 576 matched clusters, averaging the two
mixes within each cluster. This comparison includes unmodified
PostgreSQL and three other builds. It measures the effect of where
the processes ran.

[Placements](tables/placement.csv) · [Spread](tables/spread.csv) · [Clocks](tables/rates.csv) · [First and later blocks](first.md)

## Checks on the estimate

On the original statement the primary comparison gave −0.060 µs.
Subtracting this control inside each cluster gave +0.414 µs, with
an interval from −0.151 to +0.797. Taking the median within each
history instead of the mean gave +0.527 µs. Repeating the median
on [each subset of three runs](tables/triples.csv) gave +0.206 to
+0.812. Those twenty subsets overlap.

I sampled [six whole runs](reading.md) with replacement. These
intervals describe the spread I saw here. I kept the same twelve
histories. They don't estimate how common each history is.

[Change the comparison offline](readers.html) · [All tables](tables.md) · [Back to the experiment](README.md)
