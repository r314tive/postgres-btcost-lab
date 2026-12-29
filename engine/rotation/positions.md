# Does the sign follow the positions?

In the [first cost test](../price/README.md) B took less time than
D on Packed. Averaging four rotations gives each label the same
positions. It also gives me four times as many readings.

I can compare two groups with the same number of readings instead.
In rotation 2 I give B all the positions D had in rotation 0 and
give D all the positions B had. B and D use the same prepared
statement. Both run the live decision on kfixed.

Let x be B minus D on Packed in rotation 0 and y the same difference
in rotation 2. Compare the two ways of pairing them.

- By label, take (x + y) / 2.
- By position, take (x − y) / 2. This always subtracts the time
  in D's old positions from the time in B's old positions.

I expect x to be negative and y positive on kfixed. Opposite
signs imply a larger absolute difference by position than by label.
Check the means over six runs. Report the individual runs and
[paired intervals](../scaling/reading.md). Try it on unmodified
PostgreSQL too. I have no prediction for the other mixes.

Positions include the order of the other statements. This doesn't
isolate the first block.

I added this comparison during the [rotation test](protocol.md)
before reading any of its timed results.
