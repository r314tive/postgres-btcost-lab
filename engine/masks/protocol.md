# Why four?

With six CPUs available I saw more time on the run queue from the
fourth reader on. A reader here has a client and a PostgreSQL backend.
With four readers those eight processes share six guest CPUs. They
can sleep while waiting for one another. The process count alone
doesn't tell me how many are runnable.

## Move the boundary

On the same six-CPU guest, let all the readers and their backends
use a common set of two, four or six CPUs. Rotate the subset. Leave the
parent, writer and other server processes alone. Use one, two, three
and four readers in each set. Keep the two mixes, 960 calls per block
and the [same client](../placement/protocol.md).

Start with unmodified PostgreSQL and B. Sum the
[time waiting to run](https://docs.kernel.org/scheduler/sched-stats.html)
for clients and backends. Divide by the number of completed calls.
Average over both mixes and the twelve histories.

In the first three width runs with six CPUs I got 0.36 µs at three
readers and 11.23 at four. For this check I'll use 2 µs as a line
between the two. I chose that line after seeing the difference.
Here is my prediction for the first reader count above it.

| CPUs available | Readers |
| ---: | ---: |
| 2 | 2 |
| 4 | 3 |
| 6 | 4 |

For each row also report the change from the previous reader count,
the individual epoch means and the [whole-epoch intervals](../scaling/reading.md).
The two smaller sets are the new tests. The six-CPU case is a repeat
with two mixes and extra location readings.

## Check the time saved

Also run kpool and kfixed. Measure the saving on B with the same
allocator. Check A separately. Compare the absolute difference in
the change in saving between the two orders within an epoch and
history. Look at the first pair and the next three separately.
A rise in waiting alone doesn't imply a rise in elapsed time or a
different choice of index.

Exclude the six control clusters for s24 and s43. Use six new shuffled
orders and their reverses. Keep all blocks. Stop on a wrong plan,
mask, reply, counter or schedule. This gives 432 timed Workbench
clusters and 79,626,240 calls.

[Order](masks.py) · [SQL hashes](inputs.json)
