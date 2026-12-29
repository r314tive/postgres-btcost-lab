# Can I keep four connections?

In the [CPU test](../masks/README.md) each new reader added both a
client and a backend. The wait to run and the variation in the
saving went up when the number of these processes exceeded the
number of guest CPUs. I'd like to change the number of clients
without changing the work on the four backends.

## Work

Keep four active connections, one outstanding request at most per
connection and 240 lookups per connection. Each block has 960 calls.
On Even each connection gets 60 calls on key 7. On Packed one gets
all 240. Rotate that connection. Each mix has its own warmed sessions.
Use the same twelve update histories and the same two statements,
A and B, as in the [original experiment](../scaling/protocol.md).

Try one, two and four client processes on six shared guest CPUs.
Each client serves four, two or one socket at a time. Use the same
[libpq loop](https://www.postgresql.org/docs/19/libpq-async.html)
with `poll` in all three. Check the row and consume the end of the
result before submitting another request on that socket. A busy
connection needn't hold up one whose answer is ready.

Also run the original blocking loop with four clients. Repeat all
four settings on four shared CPUs. Rotate the subset. Each setting
gets fresh connections in the same Workbench cluster. Balance
positions and adjacent settings across histories and runs.

## What should change?

Start with six CPUs and compare two clients with four using `poll`.

- On unmodified PostgreSQL and B I expect the sum of client and
  backend time waiting to run to fall from above 2 µs per completed
  call to below it. Take the mean of Even and Packed. Count each
  client just once. With four CPUs I expect two clients to be
  above the same line.
- Compare kpool and kfixed on B with the same batch allocator. For
  each mix subtract elapsed time on kfixed from kpool. Take the
  saving on Packed minus the saving on Even. Call this D. For each
  history and run take the absolute difference in D between a
  shuffled schedule and its reverse. I expect less disagreement
  with two clients than with four on six CPUs.

Check the signs on the means of all six runs. Report the
[whole-run intervals](../scaling/reading.md) and each paired change.
Try the same calculation with A minus B on the unmodified server,
where both statements have the same plan. Also show the comparison
on four CPUs. Changing how many sockets a client handles changes
which replies it can service at once.

## What did I pay?

Time the whole block from release to the last reply. Include polling,
checking each row, choosing an index and returning to the original
plan if the probe fails. Compare the two thresholds with kpool and
with unmodified PostgreSQL in each setting. Show the total change
from four blocking clients on unmodified PostgreSQL to each of the
client settings on the same build and on kfixed. A steadier estimate
could still come from a slower client.

## Stop

Check s24 and s43 on all three builds and exclude those six clusters.
Use six shuffled schedules and their reverses. Keep every block. Stop
on an incomplete schedule, wrong result, plan, count, mask or clock.
This gives 432 timed clusters and 53,084,160 calls on local sockets.
I wrote this after the CPU test and before running this client.

[Schedule](sockets.py) · [Frozen inputs](inputs.json) · [Reproduction](replay.md)
