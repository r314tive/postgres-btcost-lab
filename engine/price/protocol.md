# What if I knew the index in advance?

The [reader experiment](../scaling/protocol.md) charges for the choice.
I also want to separate the time saved by a different path from the
time spent finding it. I planned this check during the first width
run, before calculating the new timing differences.

## Keep the path

Use the same twelve update histories and the same two keys. In this
fixture the writer holds its transaction open. Both queries return a
single known row. Nothing else changes the table during timing.

On a separate build, record the path the two thresholds take for
each key during EXPLAIN ANALYZE. For one statement use those two
answers directly. Keep the same generic plan, scan wrapper, batch
allocator and result checks. Still open the original scan. If the
recorded answer is V, open V too.

Run the ordinary choice alongside this replay. Count executions by key
and check that the choice matches the recorded path every time. Stop
on a mismatch. The ordinary choice and replay both pay for these checks.

This gives the replay advance knowledge of two answers. It still uses
a small lookup and the wrapper. The difference measures the extra cost
of the ordinary decision over that shortcut, including work saved by
reusing a batch. I wouldn't use these two stored answers after a change
to the data.

## Take four readings

| Arm | Statement | On the diagnostic build |
| --- | --- | --- |
| A | Original | Use U |
| B | Wrapped | Make the choice |
| C | Same as B | Replay the recorded choice |
| D | Same as B | Make the choice again |

Also run all four arms on the original kfixed binary. There C goes
through the ordinary choice with the same application name as C on
the diagnostic build. This measures a difference where I expect none.
B and D give a second check in each build.

Use `T = (B + D) / 2`. Report all three times in µs per completed call.

```text
Saving with advance knowledge    A − C
Extra cost of choosing          T − C
Saving after choosing           A − T
```

The first line minus the second must give the third. Report T minus C
on the original binary alongside the diagnostic value. Also subtract
the original value as a sensitivity check. Use the original binary
for the actual saving against A. Both builds use the batch allocator.

## Run

Use 1, 4 and 8 readers, 960 calls per block and the same four mixes.
One connection per reader and mix, two prepared statements per connection.
Use four permutations of A, B, C and D. Each arm appears in each
position once and each ordered pair of different arms appears once in
adjacent positions within a permutation. Rotate the mix, busy reader,
release order and order of reader counts. Time from release through
the last reply. Read scheduler counters outside the block.

Use s24 and s43 as checks on both builds. Exclude these four clusters.
Run six shuffled orders with their reverses, both builds on all twelve
histories. This gives 288 timed Workbench clusters and 53,084,160 calls.
Keep all completed blocks. Use the same [epoch weights and intervals](../scaling/reading.md).
Show all four arms, the CPU cost on the backend, the records by
history and the effect of concentrating calls on one of four readers.
The previous four-reader comparison remains the primary one.

[Inputs](inputs.json) · [Order and SQL](fixture.py)
