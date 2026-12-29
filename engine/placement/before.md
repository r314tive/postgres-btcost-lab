# What can I tell before release?

In the [first placement run](protocol.md) I tried reading the CPU
numbers just before release. When the four connections shared six
CPUs, 98 of 192 blocks on the even mix had both kinds of connection.
Some clients were on the same CPU as their backend, others were on a
different CPU. I used unmodified PostgreSQL and both statements.

The clients on different CPUs accounted for 67% of the readers in
those blocks and 84% of the last finishes. I expect the second figure
to stay above the first in t2 to t6. Check four shared CPUs as well.
Weight each mixed block equally. Split ties for last place equally.

## Does that explain the difference between orders?

For each shared set I fitted a straight line on unmodified PostgreSQL
in t1. Both statements and both mixes go in, 384 blocks per line.
The input is the number of clients on the same CPU as their backend
at release. The output is elapsed µs per completed call.

| CPUs | Slope |
| ---: | ---: |
| 6 | −1.767014 |
| 4 | −3.201451 |

For each history take the [change in saving](../scaling/protocol.md#compare)
in the forward order minus the same change in reverse. Replace each
elapsed time with the fitted value for that block. The intercept
cancels. Compare the mean absolute error with predicting zero. Use B
on kpool and kfixed. Show A as a check.

In t1 the error on B increased from 1.44 to 1.97 µs with six CPUs and
from 6.26 to 7.26 with four. I'll use the same slopes at full precision
in t2 to t6. These are existing observations in the same experiment.
I need the CPU readings from each of the blocks to make this comparison.
The index choice doesn't use the readings.
