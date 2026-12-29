# If the second index returns 96 more entries

I looked at two [earlier pairs of tables](../readers/prepare.py).
On each table the rule picked the second index for key 7.

| Updates to key 7 | Other rows at the same version | Default | Poll |
| ---: | --- | ---: | ---: |
| 473 | 5 to 108 | 3.498 | 3.616 |
| 715 | 50 to 102 | 1.335 | 1.613 |

The last two columns give the drop in the saving on Packed in µs
per completed call. I compared the original statement and the live
choice on the same connection. See `within` for `small` and `many`,
then `middle` and `broad` in [default](../hosts/tables/default/histories.csv)
and [poll](../hosts/tables/poll/histories.csv). I also looked at two
Ubuntu runs with the Alpine kernel. I chose these examples after
seeing the timings. The order of the calls could differ.

## A prediction

Keep 473 or 715 updates. Try 15, 63 and 111 other rows at `ver = 7`.
Including key 7 itself I expect 16, 64 and 112 entries in the second
index scan. Keep the table at 12,000 rows. Use the same code, query
order, four rotations and release order within each group of three.
Change just the cutoff in the INSERT. Keep the writer open.

On Packed I expect **3 µs less saving per completed call** at 112
than at 16, allowing 0.75 µs either way. I rounded the earlier drop
per additional row to about 0.031 µs and multiplied by 96. Check
the four means separately, one per update count and idle setting.
I also expect the estimate at 64 to be within 0.5 µs of the average
of the two ends. These are tolerances for the predictions.

Use A minus the average of B and D on kfixed. A uses the original
plan. B and D make the decision at execution. I expect the original
index on key 8 and the second on key 7 for both live and recorded
choices throughout. Check the batch counts on the live plan.
Report an unexpected path or count as a failed prediction.

## Checks

Keep each [block](../rotation/protocol.md) at 960 calls. On Packed,
one reader makes 240 calls on key 7. On Even, each of four readers
makes 60. Also keep the two single-key mixes. Check for a drop on
key 8 alone, where the second index shouldn't open.

Report both times, the savings against unmodified PostgreSQL and
against the same allocator. Show the [replay comparison](../hosts/costs.md)
separately. Check whether the estimated drop comes from the gross
saving or from time spent choosing. Show the live vs live control.
The live times already include the decision.

Use [the same six-CPU guest](../hosts/lab.md), with default idle (D)
and polling (P). Start with a control boot on each, 31 and 83 other
rows at 473 and 715 updates respectively. Leave both out. Run six
pairs in order DP, PD, PD, DP, DP, PD, a fresh boot for each schedule
and setting. Each timed boot has six tables, four builds and two
opposite orders. Expect 48 Workbench clusters and 11,796,480 calls.
Stop on missing records, bad replies or different builds.

Average the rotations and orders within a boot. Use all 46,656
ordered draws of six pairs with replacement for 95% intervals.
Keep the same pairs together, including when comparing drops between
settings. Show all signs. These are new inputs for the same two update
histories. I won't infer a cost per index entry on other workloads.
