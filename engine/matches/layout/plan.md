# Same matches on different pages

After the first timed pair in [this test](../plan.md), I looked at
the forced index scan **after** the timed calls. On the build with
two thresholds, the scan showed 16 shared buffer accesses at 16
matches. At 64 and 112 it showed 33 in both cases. Unmodified
PostgreSQL gave 31, 65 and 65. The calls before that scan differed
between builds.

Those counts include the index and can count a buffer more than
once. How many different heap pages held the matching rows?
Would moving them change what I saved at a fixed count?

I tried [different heap layouts](../../../snapshot/notes/heap-results.md)
on another query earlier. Here I want the time of the four clients,
including the decision in the executor.

## Move rows before building either index

Keep the same 12,000 rows. At 473 and 715 updates use 64 and 112
matches on `ver = 7`. Run both insert orders on each table.

- **Spread** inserts in order of account code as before.
- **Close** puts the 111 possible extra matches in positions 12 to
  122 in the order of the remainder used to assign `ver`. Move the
  displaced rows into the vacated positions in order of code.
  This is one permutation for both counts. Keep codes 7 and 8 in
  their original positions.

I expect the 64 and 112 rows to occupy **29 pages on Spread and
two on Close**. Record the visible codes and tuple locations after
timing, while the writer is still open. Check that the codes and
frequencies match and that the second index returns the same
number of candidates. Check both plans on key 8 too.

The insert order can change statistics and index contents as well
as the locations of the matches. This is a test of two layouts.
I won't use it to put a general price on a heap page.

## First comparison

Use [Packed and four rotations](../../rotation/protocol.md).
On each connection subtract the mean of the two live statements
from the time on the original path. Compare that saving on Close
with the saving on Spread. I expect at least **1 µs more saving per
completed call** on Close. Check the eight means separately, one per
count, update history and idle setting. I expect the original index
on key 8 and the second on key 7.

Then go from 64 to 112 matches within each layout. I expect less
saving at 112. Compare with unmodified PostgreSQL and with batch
reuse alone. Check the cost over replay, the saved time after
choosing and the live vs live control. Keep Even and the single-key
mixes. On key 8 alone I expect the absolute change from moving the
rows to be below 0.5 µs.

I time to the last reply and divide by 960. The choice and any
discarded work count. I'm changing the input to the test. I don't
charge for rearranging a live database or propose doing so.

## Order and checks

Use the [same guest](../../hosts/lab.md), four builds and six
schedules. Try both layouts first at 32 matches with 473 updates
and 84 with 715, on each idle setting. Keep these controls separate.
Use fresh boots in order DP, PD, PD, DP, DP, PD. Each timed boot
has eight tables in opposite orders, 64 Workbench clusters and
15,728,640 calls.

Stop for a changed build, missing records, bad replies, different
logical input within a pair or inconsistent replay. Retain misses
of the page, plan and timing predictions. Average the orders and
rotations within a boot. Use all 46,656 ordered draws of six
schedules with replacement for 95% intervals. Keep each pair
together. Show all signs.
