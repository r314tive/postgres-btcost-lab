# Can I get a steadier comparison from the same calls?

I added these checks after reading [the first pair](protocol.md).
I saw the placement gap on the original server fall from 21.36 to
2.63 µs per completed call. The disagreement between orders was
1.91 and 2.05 µs. On the second boot much of it was in the time
between the average and the last finish on Packed.

Use pairs 2 to 6 for the checks below. Keep pair 1 in the main
six-pair results and show it separately here. Report each pair.
Keep the same histories, builds and blocks in both calculations.

## Which part moved?

For the [placement runs](protocol.md), let `x` be the change in saving
on Packed relative to Even in the forward order, less that in reverse.
I used `|x|` to measure disagreement. Split `x` three ways.

1. Time in the average client loop, difference between the average
   and last finish, and the remaining time at release and collection.
2. Packed and the negative of Even.
3. On Packed, the start delay, loop time of the reader with all
   240 calls on key 7, time until the last finish, and collection.
   At four readers only.

Multiply each component by the sign of `x` before averaging. This
keeps the components additive. A negative term offsets some of the
others. It isn't a claim about what caused them.

Check the first two splits at three and four readers sharing six
CPUs. At four I expect a larger contribution from the gap between
average and last finish with polling than with the default. Repeat
on A, which keeps the original path. Check when all four clients
share a CPU with their respective backends too.

## Use each observation twice

In the [rotation runs](../rotation/protocol.md), use kfixed only.
Use A for the original statement and T for the mean of B and D,
which both choose an index. Average the four rotations first.
Each order has its own A and T. Calculate the same saving two ways.

| | First | Second |
| --- | --- | --- |
| Same cluster | A₁ − T₁ | A₂ − T₂ |
| Exchange the two A readings | A₂ − T₁ | A₁ − T₂ |

In each row, subtract the saving on Even from that on Packed. Take
the absolute difference between first and second. Average over the
twelve histories. I expect less disagreement in the first row in both
guest settings. Check the same arithmetic on duplicate statements
B and D.

The mean saving is identical by construction. The clock still
includes the decision. I'm looking for common variation within
a cluster. The second row is a rearrangement of the same observations,
so it gives no independent replication or estimate against stock
PostgreSQL. A practical comparison with the original server still
requires a separate build.
