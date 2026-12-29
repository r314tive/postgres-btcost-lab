# Which CPUs can run the guest threads?

I [pinned the clients in Linux](../placement/README.md).
I left the QEMU threads free to move in Windows.

Does it matter whether the six vCPU threads can use the same six
logical processors or each has one? I expect less disagreement
between opposite orders at four readers with one per thread.
I also expect that moving all the backends away from the clients
in Linux will still cost time on unmodified PostgreSQL.

## Three settings

Use [the same host, image and builds](../hosts/lab.md).
Leave Linux at its usual idle setting. Change only the Windows
affinity of the six vCPU threads of this guest.

| Setting | Allowed logical processors for a thread |
| --- | --- |
| Any | All 32, as before |
| Set | The same six for all six threads |
| Pin | One of those six per thread, all different |

Use one logical processor on each of six separate cores sharing
an L3 cache. Alternate between the two caches. Rotate the assignment
on Pin by the schedule number minus one. For example, on schedule 2,
vCPU threads 0 through 5 get 22, 24, 26, 28, 30 and 20.

| Schedule | Boot order | Set and Pin |
| --- | --- | --- |
| 1 | Any Set Pin | 4 6 8 10 12 14 |
| 2 | Pin Set Any | 20 22 24 26 28 30 |
| 3 | Set Pin Any | 4 6 8 10 12 14 |
| 4 | Any Pin Set | 20 22 24 26 28 30 |
| 5 | Pin Any Set | 4 6 8 10 12 14 |
| 6 | Set Any Pin | 20 22 24 26 28 30 |

Use a fresh boot for each entry, one at a time. Check all three
settings on the short controls first. Verify which threads QEMU
reports, their owner, masks and CPU time. Read the masks back
at the boundaries of each test. Keep failures separate.

No processor is reserved. Other host threads can still run there.
These masks concern QEMU threads. They don't trace where the
hypervisor did the work. All boots are still under WHPX.

## What I'll compare

Use the [six schedules and the same checks](../hosts/protocol.md).
Each setting gets 1,152 timed clusters and 212,336,640 Workbench
calls, plus controls and pgbench. Don't count the controls.

1. For four readers free to run on six guest CPUs, take the
   [disagreement](../hosts/reading.md#scatter) in the change in
   saving from Even to Packed. Use the same allocator on both
   builds, statement B. My main comparison is Set minus Pin.
   Positive means a smaller disagreement with one processor per
   thread. Also show A, three readers and a change of baseline
   to unmodified PostgreSQL.
2. On Pin, take Across minus Together on unmodified PostgreSQL,
   Even, statement B. Check both times, the same gap under the
   other settings, one reader and pgbench SELECT 1.

Show the savings against unmodified PostgreSQL, the allocator
control and [the price of the decision](../hosts/costs.md) on
six shared guest CPUs. Count any return to the original plan.
Report the wall and CPU time of the drivers separately.

Give each schedule the same weight. Use all 46,656 ordered draws
of six schedules with replacement for 95% intervals. Keep the
three settings together on each draw. Show all signs. The other
differences help read these two. With one machine and two sets
of CPUs I won't estimate an effect of L3 cache size or locality.
