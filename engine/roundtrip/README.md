# Can I see it without an index?

I took the table out of the query.

```sql
SELECT 1 AS tenant, $1::text AS code, $2::integer AS ver, 'x'::text AS pad;
```

I got the same four values. The plan was just a Result node.
I also tried [SELECT 1 with pgbench](pgbench.md) on an empty cluster.

I put one client and one backend on each of four guest CPUs. Then
I [moved all four backends](../placement/README.md) so each client
shared a CPU with somebody else's backend.

![Time to finish 960 calls on unmodified PostgreSQL, divided by 960](windows.svg)

With one call outstanding per reader the move cost 19.68 µs per
completed call even without the table. At eight it cost 3.40.
The difference fell in [all six runs](tables/epochs.csv). The fall
was 16.28 µs, with a [95% interval](../scaling/reading.md) of
15.98 to 16.63. With the lookup it was 17.32 µs, 16.88 to 17.71.

I sent a Sync after **each** execution. I changed how often the
client flushed its buffer and waited for replies. The clock includes
entering and leaving pipeline mode. I didn't time individual replies.

## Six shared CPUs

I also let the processes move. With four readers on unmodified
PostgreSQL I got these means over the two mixes.

| Statement | Window | µs per completed call | Client and backend timeslices per call |
| --- | ---: | ---: | ---: |
| Result | 1 | 22.38 | 2.04 |
| Result | 8 | 6.50 | 0.55 |
| Lookup | 1 | 29.06 | 2.03 |
| Lookup | 8 | 14.16 | 0.84 |

I read the [scheduler counters](../placement/protocol.md#count-movements)
outside the timer. Changing the window also changed the work the
client did. I can't price a context switch from this comparison.

[All reader counts](tables/rates.csv) · [Placement](tables/placement.csv) · [One window against the other](tables/windows.csv)

## Would I still check the second index?

Here I used the lookup. Even gives each reader 60 calls on key 7.
Packed gives one reader all 240. I kept the batch allocator fixed
and paid for the choice on the clock, including any work discarded.

| Saved, µs per completed call | Even | Packed | Packed − Even | 95% interval for the difference |
| --- | ---: | ---: | ---: | ---: |
| Window of 1 | −0.094 | +0.263 | +0.357 | −0.062 to +0.758 |
| Window of 8 | −0.093 | +1.091 | +1.184 | +0.892 to +1.562 |

At eight I saved 6.86% on Packed, with an interval of 5.42% to
8.71%. Against unmodified PostgreSQL, including batch reuse,
I saved 7.09%. I still finished sooner on
Even, 12.35 against 14.83 µs per completed call with the thresholds.

After the run I compared the last two rows directly. The difference
in saving grew by 0.827 µs, with an interval of 0.516 to 1.133.
On Result I got −0.019 µs, −0.209 to +0.188. I also checked the
other placements. With the pairs together even the Result control
gave a small shift, −0.022 µs, −0.042 to −0.005.

[Net time](tables/savings.csv) · [Each mix](tables/interactions.csv) · [Change between windows](tables/window_effects.csv) · [Original synchronous test](../scaling/README.md)

## Did the two orders agree any better?

After runs 1 and 2 I made [two predictions and a control check](order.md).
I took the absolute difference in Packed − Even between the two
orders of the same history. Here are the changes in that disagreement
on the four remaining runs. A negative number means closer agreement.

| Change, µs per completed call | Run 3 | Run 4 | Run 5 | Run 6 | Mean |
| --- | ---: | ---: | ---: | ---: | ---: |
| Six shared CPUs, eight against one | −0.287 | −0.253 | −0.019 | +0.093 | −0.117 |
| Across, eight against one | −0.174 | −0.087 | +0.039 | −0.187 | −0.102 |
| Six shared CPUs at one, subtract Result first | −0.281 | −0.020 | −0.235 | +0.002 | −0.134 |

On six CPUs I expected less disagreement. It fell from 1.46 to
1.34 µs. In the first two runs it had fallen from 2.53 to 1.27.
On Across I expected more. I got less. Subtracting the control
helped a little on average. I kept those extra statements out
of the time saved. [All runs and reader counts](tables/orders.csv)

## Check the records

I [stopped the first attempt](stopped.md) on a counter mismatch.
The repeat used six controls and [432 timed clusters](tables/stages.csv),
119,439,360 calls. Run these here with Python 3.10 or later.

```sh
python3 -B stopped.py
python3 -B check_turns.py
python3 -B windows.py
```

[Protocol](protocol.md) · [Workbench records](runs.tar.gz) · [Run it again](replay.md) · [One to twelve readers](../scaling/README.md)
