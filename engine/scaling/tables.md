# Reading a row

A block ends when the last reply arrives. All time columns use µs
per completed call unless the name ends in `_s` for seconds. A smaller
`elapsed` is better. A positive `saved` means the second build used
less time. The columns ending in `_lo` and `_hi` are the paired
[epoch intervals](reading.md).

## Find a comparison

- `profile` is `width` for warmed readers, `pin` for the separate
  placement run at four readers or `startup` for new connections.
- `policy` is the [CPU and block setting](protocol.md#change-the-scheduling-conditions).
  Wide occurs in all three profiles. Keep them separate.
- `calls` is the total per block, shared equally. Long has 3,840.
  The other settings have 960.
- `even` and `packed` both have 25% of calls on key 7. `only8` and
  `only7` contain one key each.
- A keeps the original plan. B may choose. At startup I measured B only.
  On native and kpool the two statements use the same plan.

## Savings

[comparisons.csv](tables/comparisons.csv) compares B across builds.
`saved` is `base_us − alternative_us`. `pct` uses `base_us` as its
denominator. `net_s` is the time saved at 100 million calls after
subtracting `fee_s` once. `break_even_m` is in millions of calls.
It's blank unless the extra charge and the saving are both positive.
`positive_cases` counts positive differences among the twelve history
means. `smallest` and `largest` are the extremes of those differences.

[loads.csv](tables/loads.csv) compares packed with even on the same
build. Positive `extra` means the calls took longer when packed.
I added this after looking at the warmed results. A larger saving
from the thresholds can go with a longer total time.

[within.csv](tables/within.csv) compares A with B on one build.
[histories.csv](tables/histories.csv) gives the individual B times.
[paths.csv](tables/paths.csv) counts the paths in the checks of B
on key 7 before timing. U is the unique index on code and V is the
index on tenant and version. There is no plan check on startup sessions.

## Splitting the time

[pooled.csv](tables/pooled.csv) averages B on the four common builds
and the even and packed mixes. The linear estimate is absent from
the placement and startup experiments, so I leave it out of these
averages at every width.

[rates.csv](tables/rates.csv) gives the means behind the comparisons.
`start`, `work`, `gap` and `reply` add up to `elapsed`.
`last_hot` is the fraction of blocks where the last reader had any
calls on key 7. `last_first` is the fraction where it was the first
reader signalled. `overlap` is the part of the block during which all
readers were inside their loops.

`client` and `backend` sum CPU time over all readers on each side.
`client_wait` and `backend_wait` do the same for time waiting to run.
`cpu` and `queue` are the sums over both sides. `last_cpu` and
`last_wait` use only the last reader and its backend. `monitor`
measures the cost of reading the counters outside the block. The
fields are blank on Plain and at startup.

## Moving key 7

[interactions.csv](tables/interactions.csv) gives the change in
saving `d = packed − even`. Start with width, four readers, kpool,
kfixed and B. The percentage uses the base B time with an even mix.
`e1` to `e6` give each estimate. The two `drop_epoch` columns give the
range after leaving out one epoch at a time. `drop_case` does the
same for histories. `median_d` uses the earlier median calculation.

[epoch_rows.csv](tables/epoch_rows.csv) splits the kpool to kfixed
comparison into parts in each epoch. [placement.csv](tables/placement.csv)
subtracts Right from Left within the separate four-reader run. D and
D_gap refer to the change in saving and the contribution from the
last finish. The other rows average the four builds and both mixes. For those rows
`lower_on_left` counts how many clusters had a smaller value on the
left after averaging both mixes within each cluster.

[spread.csv](tables/spread.csv) compares the two orders within an
epoch and history. `mean_absolute` and `median_absolute` summarize
the absolute difference in the saving between the two orders.
The range from `smallest` to `largest` is over six epoch means.

[spread_changes.csv](tables/spread_changes.csv) compares that
[mean absolute difference](variation.md) between two conditions in
the same clusters. `before` and `after` identify the comparison,
independent of execution order. `first` and `second` give the two
means. `change` is second minus first. I subtract within an epoch
before taking the interval. I repeat this for `work` and `gap`.
Their absolute differences needn't add to the one for `elapsed`.

[triples.csv](tables/triples.csv) is an exploratory check I added
after the first epoch. For four warmed readers I took each of the
twenty ways to pick three epochs and used the old median within
a history on kpool and kfixed. The subsets overlap, so the resulting estimates are dependent.

[order.csv](tables/order.csv) keeps [the four pairs](order.md)
separate at four readers on kpool and kfixed. `even` and `packed`
are the savings on B. `first` selects which arm ran first in a
pair. `both` keeps every history. For a single pair, selecting A
or B first gives six histories each. Those two subsets differ.
For `later` and `all` I first average the selected pairs within
each history. `abs_mean` takes the absolute difference in D
between orders after that averaging. `abs_single` takes the
absolute difference for each pair before averaging. A smaller
number means that the two orders agreed more closely.

[sequence.csv](tables/sequence.csv) gives the elapsed time and
gap in block order on unmodified PostgreSQL at four readers.
Each position has 144 observations. Both statements and all mixes
are equally represented at each position. The two profiles have
different numbers of mixes and connections.

[accuracy.csv](tables/accuracy.csv) checks the [single-reader
prediction](prediction.md) on w4 to w6 and on Paired in p4 to p6.
[observed.csv](tables/observed.csv) gives the per-history differences.
`error` is the mean absolute error in D. `zero_error` is the error
from always predicting zero. `closer` counts histories where the
single-reader prediction had a smaller absolute error.

[stages.csv](tables/stages.csv) counts clusters, blocks and completed
calls. `cluster_s` includes cluster setup and Workbench. `timed_s` sums
the parent timers. `counters_s` is separate. The controls are marked.
