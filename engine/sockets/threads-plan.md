# Does it carry over to pgbench?

With four connections I got a [small decrease in elapsed time](README.md)
on six CPUs and an increase on four when I went from four polling
clients to two. This was on unmodified PostgreSQL. I wrote this
check after seeing all six runs.

Use just one pgbench process. Run `SELECT 1` in prepared mode with
four connections. Compare two worker threads with four. This changes
the number of connections per [worker](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/bin/pgbench/pgbench.c#L7424-L7478).
There is no index choice here.

Start with 240 calls per connection, the same count as above.
I expect two threads to take less time on six CPUs and more time
on four. Check the signs of the means over six runs. Use a million
divided by TPS from each pgbench report. Also time the whole command
including connection and exit. Try 10,000 calls per connection as a
check on short runs. Each invocation gets new connections.

Use the same allowed CPUs for the server and pgbench. Rotate the
four-CPU subset and alternate which set goes first. Use a fresh
Workbench cluster with the s24 setup and a separate empty cluster.
Alternate which setup goes first. Check each separately. I expect
the same two signs in both. This uses the same guest and server
binary as the [single connection](../roundtrip/pgbench.md).

Run the four combinations of thread count and length once and
then in reverse. Average the two readings for each. Compare the
difference between CPU sets inside each run. Keep both timings
and [resample runs](../scaling/reading.md).

Check one separate cluster of each kind first. Leave those two
out. Stop on a wrong mask, build, mode, count, order or failure.
Keep all readings from the 24 timed clusters, 192 invocations and
3,932,160 calls.
