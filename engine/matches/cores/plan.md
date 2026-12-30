# Six logical processors on six cores or three?

I noticed two speeds on [Packed](../times.md). With `idle=poll` in
the guest, unmodified PostgreSQL took between 6.540 and 6.625 µs per
completed call on the first two boots and 9.970 to 10.411 on the
other four. I chose the split after seeing [these times](../pace.csv).
I don't know which processors the host used on those boots.

In [the earlier host test](../../affinity/README.md) I gave each
vCPU thread a logical processor on its own core. What if I give
two threads the two logical processors of one core?

## One change in Windows

Keep the six guest CPUs, the Linux workload and the ten programs
from the [index count test](../plan.md). Use one L3 group on
[this host](../../affinity/method.md). In Windows, give each of
the six QEMU vCPU threads one logical processor and keep it there.
Use only numbers 20 through 31.

- **Six** uses one logical processor on each of six cores.
- **Three** uses both logical processors on each of three cores.

Rotate the cores between schedules. Over six schedules use each
of these twelve logical processors three times for Six and three
times for Three, at each idle setting. The two settings have the
same number of logical processors and different physical capacity.
The masks constrain QEMU threads. They don't trace the hypervisor.
Other Windows processes can use these CPUs too.

## Before looking at the new times

Start from unmodified PostgreSQL, Packed, statements B and D.
Average over the six tables, both cluster orders and all rotations
on one boot. Use the same time to the last reply divided by 960.

On each schedule take 100 × (Three / Six − 1). I expect **at least
20% more time** on average with polling. I also expect the mean
increase in percent to be larger with polling than at the default
idle setting. Compare the percentages within each schedule first.

I expect a larger saving against unmodified PostgreSQL on Three
with polling. Check whether the live calls also finish sooner.
Show the price of choosing over replay, the original and live plans
on the same connection, the allocator control and the live vs live
comparison. Keep the decision, discarded work and fallback in the
live times. Show Even separately. Also check the finish times and
guest scheduler counters for the reader of code 7 on Packed.

## Order

Use a fresh boot for each entry. D means default idle, P polling.
Do four controls first, with 32 and 84 matches. Exclude them.

| Schedule | First | Second | Third | Fourth |
| --- | --- | --- | --- | --- |
| Check | D6 | D3 | P3 | P6 |
| 1 | D6 | D3 | P3 | P6 |
| 2 | P6 | P3 | D3 | D6 |
| 3 | P3 | P6 | D6 | D3 |
| 4 | D3 | D6 | P6 | P3 |
| 5 | D6 | D3 | P3 | P6 |
| 6 | P6 | P3 | D3 | D6 |

Check the thread IDs twice and read back the masks. Stop for
missing samples, wrong masks, changed programs, bad replies or
a disagreement with the replayed path. Keep timing misses. Expect
48 clusters per timed boot, 1,152 in all and 283,115,520 measured
calls. Use all 46,656 ordered draws of six schedules with
replacement, keeping each group of four together. Give both
ends of the 95% interval and all six observations.

If the times separate here, this will show what a deliberate
change of allowed processors can do in this guest. It won't
identify the cause on earlier boots or the time I'd get on a
[direct Linux boot](../../hosts/portable/direct.md).
