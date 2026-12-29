# Which CPUs have to stay busy?

[Polling on all six guest CPUs](../hosts/README.md) changed both
sides of the comparison. I also saw [time in the guest scheduler](../wakeup/README.md).
I'd like to check whether the location of extra work matters.

Keep the default guest boot. Run two short-lived loops at
[SCHED_IDLE](https://man7.org/linux/man-pages/man7/sched.7.html)
while the clients do their lookups. Move the loops between guest
CPUs. Leave the clients and backends alone.

This changes scheduling too. A loop can compete with the other
process on that CPU. I can't use it to put a price on a VM exit.

Update before the main run. I [changed how I read CPU time](clocks.md)
after two rejected pilots.

## Four positions

Number the six CPUs after the usual rotation for the schedule
and history.

| Name | CPUs for the loops |
| --- | --- |
| Off | No loops |
| Spare | 4 and 5 |
| AB | 0 and 1 |
| CD | 2 and 3 |

Use the [five pinned groups](../hosts/reading.md#placement).
In One both ends use CPU 0. In Apart they use 0 and 1. In Half
the clients on 2 and 3 exchange backends. Those on 0 and 1 keep
theirs. In Together all four keep theirs. In Across all four move
to the next CPU. The three groups without fixed endpoints run
without loops and stay out of these comparisons.

Each group has four pairs of statements. Give each pair one position.
Use the same connections for all four. Start and stop the loops
outside the block clock. Check their policy, affinity, exit and CPU
time. Report CPU time separately. The wall time includes delays the
loops cause.

## Two predictions

Use unmodified PostgreSQL on Even with statement B. Divide each
block by 960. I expect both differences below to be positive.

1. For one client, take Apart minus One. I expect a larger gap with
   Spare than with AB. CD is another pair of unused CPUs.
2. With four, take Half minus Together. I expect a larger gap with
   AB than with CD. In Across minus Together neither pair of CPUs
   is special.

Show the two sides too. A smaller gap can come from slowing down
One or Together. Check the individual reader loops in Half, the
last finish and the difference between A and B on the unmodified
build. Also report the time saved by the live choice on Even and
Packed against both the original and the allocator control. Use the
same positions on both builds. Include the time to decide and any
return to the original scan.

## Order and sample size

Use a pilot with two histories and one order. Exclude it.
Then use [schedules 1 and 4](../hosts/workload.py) on four boots
each. Keep the CPU rotation and SQL. Pass one additional order
number to the client.

```text
Order   First   Second  Third   Fourth
0       Off     Spare   CD      AB
1       Spare   AB      Off     CD
2       AB      CD      Spare   Off
3       CD      Off     AB      Spare
```

Add the history rank to the order modulo four. Use 0, 2, 3, 1
with schedule 1 and 1, 3, 2, 0 with schedule 4. In each set of
four boots every position comes first once and follows every
other position once. A position also sees each reader get the
240 calls on key 7 once per history on Packed.

Use twelve histories, a shuffled order and its reverse, on `native`,
`kpool` and `kfixed`. That's 72 clusters per boot. Check each cluster
and all 128 blocks, including the groups left out of the comparison.
Keep all eight complete boots. Show the individual results and both
sets of four. The calls within a boot share connections and CPU
assignments. I won't treat them as independent trials.
