# Which connection got key 7?

I have four readers. Each has 240 calls to make. One call in four
looks up key 7. Does it matter who gets those calls?

| Block | Calls on key 7 per reader |
| --- | --- |
| Even | 60, 60, 60, 60 |
| One | 240, 0, 0, 0 |
| Only 8 | 0, 0, 0, 0 |
| Only 7 | 240, 240, 240, 240 |

In One, rotate the reader after each pair of blocks. In Even, stagger
every fourth call so that one reader in four has key 7 at a given
position. Readers don't wait for each other between calls. Use the
same table, outstanding write and number of synchronous autocommit
queries for both arrangements.

## Measure

Time from releasing the readers to hearing from the last one. Divide
by 960 for elapsed µs per completed call. I want the time to finish a
fixed amount of work. A slower reader can keep the other three waiting
at the end. Also keep each reader's elapsed time, the spread in start
times and the overlap of the four intervals. There is no estimate of
individual request latency here.

Each reader has a separate connection for each of the four conditions.
Use the same two prepared statements as in the [single reader
test](../rules/protocol.md). Warm them up and check EXPLAIN. Time the
calls, including checking every returned field. Exclude connections,
preparation, warm-up, EXPLAIN, changing application name, plan counters
and shutdown. Keep the cost of the start and finish signals. A block
finishes before setup for the next one starts.

Run A B B A B A A B. Rotate the four conditions at every step. A uses
the original plan and B enables the experiment. Both use the allocator
of the current build. On native and kpool this is an A/A test.

## Compare

Use the five [builds](../rules/protocol.md) unmodified. Keep the earlier
s24 and s43 as checks and exclude them from the estimate. Use twelve
new histories. Use three shuffled orders with their reverses and a
fresh Workbench cluster per entry. Keep every completed block.

Average the four B blocks of each kind per cluster. Take the median of
the six cluster means per history, then the mean across the twelve
histories. Let S be the time saved by kfixed against kpool. They differ
in the choice of index and share the same batch storage.

My prediction is that S is larger in One. The longest of four equally
long queues can benefit more when it gets all the expensive calls.
The primary comparison in µs per completed call is

```text
D = (kpool_one − kfixed_one) − (kpool_even − kfixed_even).
```

Report D and D as a percentage of kpool_even. Draw three order pairs
with replacement within each history, keeping all builds and conditions
together. Use 2,500 draws with seed 291219. Require the central 95%
interval above zero and a point estimate of at least 1% of kpool_even
to support the prediction. Report the reverse result symmetrically.
Otherwise leave the question open.

Compare against native as well. Show the A/A differences, individual
histories and the same contrast for the confidence table and the linear
estimate. Those are secondary checks. Account for the [earlier cost of
training](../confidence/tables/training-cost.json) separately when
projecting the time saved on 100 million calls. No fitting here.

This is a fixed batch with a barrier. A steady arrival rate, a different
number of clients and other mixes are separate questions.
