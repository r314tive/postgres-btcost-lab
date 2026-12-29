# Can I see it without an index?

During the first three [reader runs](../scaling/protocol.md) I saw
a change between three and four readers. At four, putting each
reader on the same guest CPU as its backend made a large difference.
I want to know how much of this I can get with no table at all.

```sql
SELECT 1 AS tenant, $1::text AS code, $2::integer AS ver, 'x'::text AS pad;
SELECT * FROM acct WHERE code = $1 AND ver = $2;
```

On these inputs both return the same four values. Check every row.
The first statement should have just a Result node. Give it the same
two parameters as the lookup, including the long account code.

## When does the client wait?

Use [libpq pipelines](https://www.postgresql.org/docs/19/libpq-pipeline-mode.html)
for both windows. Send one Sync for **each** execution. With a window of one,
flush the client buffer after every execution and read the row and
the sync result. At eight do that for eight executions before waiting
for the replies. Keep [the transaction boundary](https://www.postgresql.org/docs/19/protocol-flow.html#PROTOCOL-FLOW-EXT-QUERY)
after every call. Include entry and exit from pipeline mode in the
timer. Throughput doesn't measure the delay for an individual answer.

Use the [same two mixes](../scaling/protocol.md) on 1, 2, 3, 4, 6, 8
and 12 readers with six shared CPUs. At four also try Together and
Across from the [placement test](../placement/protocol.md). Each
reader keeps its own connection per mix. Prepare both statements
and warm them on that connection. Each block contains 960 calls in
total. Move the busy reader after a set of four conditions. In four
sets, use each position once per condition and each ordered pair of
different neighbours once within a set.

## Compare

Start with unmodified PostgreSQL and the statement without a table.
On four readers I expect Across to take longer than Together even
here. My main question is whether the difference shrinks with eight
outstanding requests. Average the two mixes. Use elapsed µs per
completed call.

```text
placement cost = Across − Together
change = placement cost at one − placement cost at eight
```

Also compare three and four readers with six shared CPUs. Check
the number of times the clients and backends ran from the scheduler
counters outside the timed blocks. I expect fewer per call at eight.
Changing the window also changes buffering and client work. This
cannot identify the cost of a particular context switch.

Repeat on kpool and kfixed. For the lookup, compare the cost of the
two thresholds with the same allocator. For Result the two builds
should have no reason to differ. Check the change in saving when
the calls for key 7 are concentrated. Keep this experiment separate
from the synchronous comparison.

## Stop

Check s24 and s43 on all three builds and leave them out. Run six
shuffled schedules with their reverses on the same twelve histories.
Use the same [intervals](../scaling/reading.md). Keep all blocks.
Stop on an incomplete schedule, a wrong row, a plan or counter
mismatch or a missing Sync. This gives 432 timed Workbench clusters
and 119,439,360 calls.

[Order](turns.py) · [SQL hashes](inputs.json)
