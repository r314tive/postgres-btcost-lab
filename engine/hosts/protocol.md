# How much changes if a guest CPU stays awake?

[Moving the backends](../placement/README.md) cost me time even with
one connection. I want to know whether that gap and the scatter at
four readers are sensitive to what the guest does while idle.

## One change

Use the same six-vCPU Linux image on the same Windows host with QEMU
and WHPX. Boot it with its usual command line (D) or add
[`idle=poll`](https://www.kernel.org/doc/html/v6.12/admin-guide/pm/cpuidle.html)
(P). This keeps idle CPUs busy. It can change frequency and contention
too. I expect the gap to shrink. I don't know what will happen to the
saving from choosing an index.

Check the boot setting, CPU list, compiled programs and replies first.
Run controls on both settings. Start fresh for each timed run, in pairs
`DP PD PD DP DP PD`. Pair 1 gets the first schedule on both boots, and
so on. Don't time two guests at once. Record host processor time while
the test is idle and while it runs, separately from client elapsed time.
A faster answer at the cost of busy CPUs matters here.

This comparison leaves the hypervisor in place on both sides. It
can't tell me the fraction due to virtualization. For that I'd like
a second run of the same workload directly on Linux, ideally on the
same machine. Keep results from different machines separate.

## Where the time goes

1. Repeat the [placement test](../placement/protocol.md). Replace
   the unpinned single reader with three readers sharing six CPUs.
   Use [the revised counter order](../placement/surround.py).
   Keep the other seven groups and all four builds. My first measure
   is Across minus Together on unmodified PostgreSQL, four readers,
   Even, statement B. Show the difference in this gap between D and P
   and, for a positive D gap, the fraction removed. Check separate
   minus same CPU at one reader too.
2. Repeat the [four rotations](../rotation/protocol.md) unchanged.
   At four readers with six shared CPUs compare the decision at each
   call with looking up the recorded path. Check identical labels and
   the live build without that diagnostic.
3. Run [pgbench](../roundtrip/pgbench.md) on the first two allowed
   CPUs, both directions, on a fresh cluster. This has one connection,
   no index and no Workbench client. Keep these times separate.

## What did I save?

Use the time from release to the last reply divided by 960. The
clock includes the decision, any abandoned work and a return to the
original plan. Report unmodified PostgreSQL minus the live rule and
the same difference with the batch allocator on both builds. A
positive value is a saving. Don't deduct the price of choosing twice.

For the second comparison define the change as the saving on Packed
minus the saving on Even. At four readers sharing six CPUs compare
the two opposite cluster orders within each history and run. My
measure of scatter is the mean absolute difference in that change.
Repeat on the original statement A. Keep the signs and the individual
runs too. A smaller socket gap needn't mean less scatter.

## How many?

Use s24 and s43 for checks only. Keep all twelve histories, both
orders and six schedules. For each boot setting that's 576 timed
placement clusters (70,778,880 calls) and 576 rotation clusters
(141,557,760 calls). The pgbench check adds 160,000 transactions per
boot. Stop on missing observations, wrong plans, replies, CPU masks
or builds. Keep failed attempts separate. No trimming.

Give each schedule the same weight. Use the
[earlier interval](../scaling/reading.md) with six whole pairs as
units, keeping D and P together and recomputing ratios on each draw.
The intervals describe repeatability here. The other comparisons
are checks on the two main observations, the four-reader gap and
scatter. They share the same six pairs.
