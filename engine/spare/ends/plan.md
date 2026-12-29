# Which end of the connection?

I have seen the first four boots of the [two loop test](../protocol.md).
I moved both loops from unused guest CPUs to the CPUs of the client
and the server. With one connection on two CPUs I got 23.53 µs per
lookup instead of 106.41. I'd like to move **one loop at a time**.

I use [pgbench SELECT 1](../../roundtrip/pgbench.md) for this check.
One connection, a local socket, the prepared protocol, 10,000 calls
per start. No tracing, no table, no index choice. For the index
choice itself I use the [Workbench runs](../../hosts/README.md).

## Six arrangements

Use four different guest CPUs, numbered here by role. Keep the
server on S. In Same put the client on S too. Otherwise put it
on C. The other two CPUs are X and Y.

| Name | Client | First loop | Second loop |
| --- | --- | --- | --- |
| Same | S | — | — |
| Apart | C | — | — |
| Spare | C | X | Y |
| Client | C | C | Y |
| Server | C | X | S |
| Both | C | C | S |

Use two unprivileged SCHED_IDLE loops for the last four arrangements.
Check both before and after each pgbench command. Charge their whole
CPU time, including the time outside pgbench.

Use the order Same, Apart, Both, Spare, Server, Client. Then rotate
the **labels** in table order by 1 through 5. Start the server on
the other CPU and repeat with the order reversed. Each arrangement
gets 12 starts per boot and every ordered pair of different labels
occurs twice inside the rows.

## What I'll check

On the usual boot, I expect both Spare minus Client and Spare minus
Server to be positive. With polling I expect both differences to be
smaller. I don't know which end will matter more.

Show all six times and the interaction
`Spare + Both − Client − Server`. A positive interaction means the
two individual reductions add up to more than the joint reduction.
Check the direction of the socket, the cost of the loops and time
including startup. I can't identify the time of a particular wakeup
from this experiment.

## How many?

Use the Ubuntu generic kernel and the same unmodified binaries as
in the [transfer test](../../hosts/portable/plan.md). Use one control
boot at each idle setting and leave both out. Then run four pairs,
default (D) and `idle=poll` (P), one boot at a time. Use the same
host and guest shape as the transfer test.

| Pair | Order | CPUs for the first server, client, X and Y |
| --- | --- | --- |
| 1 | DP | 0 1 2 3 |
| 2 | PD | 4 5 6 7 |
| 3 | PD | 2 3 4 5 |
| 4 | DP | 6 7 0 1 |

Keep the four pairs visible. Expect 72 pgbench starts, 720,000
transactions and 96 short-lived loops per boot. Stop on a missing
observation, failed call, wrong CPU, policy or exit. Keep failures
out of the results. Leave the host and guest power settings alone.
