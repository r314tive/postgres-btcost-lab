# Which saving did I measure?

I got three answers from one live time.

| Reference | What else can change |
| --- | --- |
| Original statement on the same connection | The path and the cost of choosing it |
| Batch reuse alone | Also the cluster and the time I ran it |
| Unmodified PostgreSQL | Also the allocator |

I used the [same two thresholds](../rules/README.md) each time.
Four readers had six guest CPUs available. The times include the
decision and any return to the original plan.

## A change of sign

On schedule 2 with Pin, I gave all 240 calls on key 7 to one
reader. The original statement on the same connection took
0.137 µs longer per completed call than the live choice.
The unmodified server in another cluster was 0.679 µs faster
than that original statement. Against that server I **lost
0.542 µs**.

On schedule 5, also with Pin, I saved 0.553 µs on the same
connection. Against the unmodified server I saved 1.091 µs.
In the [rotation test](../rotation/protocol.md) on that boot
I got 0.568 and 0.567 µs.

I decided to count opposite signs after seeing schedules 1 and 2.
I kept all six schedules. For each of the 18 boots I compared the
sign of the saving on the same connection with each of the other
two. Ties don't count as opposite signs.

| Opposite signs out of 18 | Unmodified | Batch reuse |
| --- | ---: | ---: |
| Placement, Even | 8 | 9 |
| Placement, Packed | 2 | 2 |
| Rotations, Even | 5 | 5 |
| Rotations, Packed | 0 | 0 |

For placement I used B. For rotations I used the mean of B and D.
On Packed the rotation test gave a positive saving on all three
baselines in every boot. The two tests differ in order and
number of blocks.
[Reference times on each boot](comparisons/references.csv)

## Three readers

With the same allocator on both builds, the three-reader
disagreement grew on every schedule when I went from Set to Pin.
I also saw it on the original statement, with no choice to make.

| Disagreement, µs | Set | Pin | Larger on Pin |
| --- | ---: | ---: | ---: |
| Batch reuse alone vs live | 0.547 | 1.224 | 6 / 6 |
| Both on the original plan | 0.523 | 1.435 | 6 / 6 |
| Unmodified vs live | 0.587 | 1.169 | 5 / 6 |
| Original vs live on one connection | 0.468 | 1.359 | 6 / 6 |

I added the other baselines at three readers after schedule 4.
Each number uses the [same comparison between orders](../hosts/reading.md#scatter)
as the [main test](README.md). These are several calculations on
the same calls. The six schedules are the units I resampled.
[All baselines and intervals](comparisons/readers.csv)

## Which part moved?

I went back to the comparison with batch reuse on both builds.
I split the disagreement into time in the average reader loop,
the gap between the average and last finish, and time at release
and collection.

| µs per completed call | Loops | Gap | Other | Total |
| --- | ---: | ---: | ---: | ---: |
| Three, Set | 0.513 | 0.032 | 0.002 | 0.547 |
| Three, Pin | 0.470 | 0.717 | 0.036 | 1.224 |
| Four, Set | 2.172 | 0.156 | 0.002 | 2.329 |
| Four, Pin | 1.161 | 0.806 | 0.018 | 1.985 |

The gap contributed more with Pin on all six schedules at three
readers and five at four. At four, the contribution from the
average loop fell by more than the gap rose.

I multiplied each term by the sign of the difference before
averaging, so the terms add up. These are parts of the measured
time. I can't tell what the hypervisor was doing from them.
[Calculation](../hosts/scatter-plan.md#which-part-moved) ·
[Time by schedule](comparisons/components.csv)
