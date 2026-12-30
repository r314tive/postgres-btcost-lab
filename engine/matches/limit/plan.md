# Where is the cutoff?

My [patch](../../rules/patches/kfixed.patch) has two tests with
the number 128. At plan time I multiply a value's frequency by
the estimated size of the table. Above 128 I won't try the second
index. During execution I can also stop after actually counting
more than 128 entries.

Those two tests needn't agree.

## A prediction from the earlier pages

The [earlier tables](../../hosts/default/samples/1) had 12,000 rows
on 189 pages at ANALYZE. The writer added pages. It didn't commit.
For a heap, PostgreSQL can [scale the row estimate](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/table/tableam.c#L693-L727)
with the current number of pages. My
[planner check](../../rules/patches/kfixed.patch#L191)
uses [that estimate](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/optimizer/util/plancat.c#L170-L177).

| Updates | Pages at read | Estimated rows | Last count I'd try | First I'd skip |
| ---: | ---: | ---: | ---: | ---: |
| 473 | 195 | 12,381 | 124 | 125 |
| 715 | 199 | 12,635 | 121 | 122 |

For example, 125 / 12,000 × 12,381 gives 128.97. I expect the
patch to refuse 125 even if the second index has exactly 125
entries. The estimate is my reconstruction. I'll check the
frequency, page counts, forced scan, plans and live decisions.

## Change just the column list

Use [the same inserts and four rotations](../plan.md). Try both
counts in each row above, then 128 and 129 for each update history.
Analyze tenant, code and pad. Include `ver` on one copy of each
table and omit it on the other. Both indexes exist on every copy.
Use the same reader ranks, calls and release order within each
update count. Don't update a row to hide its value from ANALYZE.

Without statistics on `ver` I expect the second index through
128. At 129 I expect the first index. I expect to open the second
and return to the first in **one out of 32** timed calls on key 7.
In the earlier [hidden](../../hosts/tables/default/decisions.csv)
case I counted 17,280 openings in 552,960 live calls on key 7
in each setting.
[The code](../../rules/patches/kfixed.patch) remembers a refusal
for the next 31 calls. With statistics I expect no opening at all
at 129. On key 8 I expect just the first index throughout.

## What I'd pay

For each update count and idle setting, take the first count
I expect to skip. On Packed I expect including `ver` to save time
against omitting it. Compare the savings from the original statement
to the live choice on one connection. Use the same comparison at
the last count I'd try as a control. Report both differences and
the difference between them. Also check 128 and 129. At 129 both
versions should read from the same index.

Use elapsed time to the last reply divided by 960. Show both
times and the savings after paying for the decision, discarded
work and any fallback. Also compare with unmodified PostgreSQL,
batch reuse alone and [a recorded decision](../../hosts/costs.md).
Keep Even and the two single-key mixes. Check the live vs live
control.

Time each ANALYZE between two server timestamps, including the local
client round trips. Separately charge the mean difference once
per 100,000 calls. Use both the raw live times and the change in
savings. These are warm prepared statements. I won't include
creating the indexes or preparing a new connection in that charge.

## Order

Run a separate control at 127 and 130 with both column lists,
473 updates at 127 and 715 at 130. Exclude these from the means.
Run the [same guest](../../hosts/lab.md) in pairs DP, PD, PD, DP,
DP, PD with the usual idle setting and polling. Keep the four
builds, six schedules and reversed orders. Each measured boot
has 16 combinations, 128 clusters and 31,457,280 calls.

Stop for a bad reply, missing block, different build or conflicting
replay. A different outcome from a prediction belongs in the
results. Give each schedule equal weight. Keep the pairs together
for all 46,656 ordered draws of six schedules with replacement.
Report 95% intervals and the signs for each comparison. These
are two selected histories in a single guest setup.
