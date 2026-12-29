# Can I move just the backends?

I saw a change between three and four readers in the first
[width run](../scaling/protocol.md). I also saw shorter blocks for
a pinned pair in the first placement records. Switching from four
shared CPUs to pairs changes both the freedom to move and the location
of the other end of the socket. I'd like to separate them.

## Move the other end

Use the same six-vCPU guest and Unix sockets. At four readers choose
four CPUs. Limit each client to one of them and keep one active
backend per CPU. Change which client that backend serves. Each letter
is a connection. Lowercase is the PostgreSQL end.

```text
             CPU 0     CPU 1     CPU 2     CPU 3
Together      A a       B b       C c       D d
Half          A a       B b       C d       D c
Across        A d       B a       C b       D c
```

Rotate the CPU numbers. Give each group fresh connections in the same
cluster. Keep two additional groups with four and six shared CPUs.
With one reader, try one CPU for both processes, separate CPUs and
the usual six shared CPUs.

My prediction is that Across will take longer than Together. The main
check here is elapsed time, averaged equally over both mixes, the
twelve histories and B on native, kpool, kfixed and kplus. Compare
the single reader on separate CPUs with both ends on one CPU too.
That case has no other client to wait for.

## Check the savings

Time the same 960 calls as in the [original experiment](../scaling/protocol.md).
Use the same ABBA BAAB sequence and its inverse. Each arm gets the
same work and distribution of keys. In Half, each reader gets all
240 calls on key 7 once per arm on the packed mix. Compare blocks
where that reader shares a CPU with its backend with the other two
blocks. The two crossed connections are always present.

Keep the earlier comparison of kfixed with kpool. For each placement
show the saving, the change in saving between mixes and its spread.
For the latter use both the range over epochs and the absolute
difference between the two opposite orders within a history and epoch.
Repeat on A as a check. A shorter block alone doesn't establish that
the rule works better.

## Count movements

In addition to [scheduler times](https://docs.kernel.org/scheduler/sched-stats.html)
read the [last CPU](https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html)
and the kernel's [migration count](https://github.com/torvalds/linux/blob/v6.12/kernel/sched/debug.c#L1112)
for each process before and after the block.
[The count changes with the CPU](https://github.com/torvalds/linux/blob/v6.12/kernel/sched/core.c#L3094-L3098).
Check the assignments in the fixed groups. In the shared groups
report migrations and the location at the boundaries. Endpoints
can't recover the exact CPU of every request.

These are guest CPUs. I didn't pin the guest to physical cores or
instrument the hypervisor. The test can identify the effect of
placement here. It cannot say which part of a wakeup took time.

## Stop

Check s24 and s43 on all four builds. Keep them out of the comparison.
Use six shuffled schedules with their reverses and the same
[epoch weights](../scaling/reading.md). Stop on a wrong plan,
affinity mismatch, wrong reply or incomplete schedule. Keep all
completed blocks. The eight groups give 576 timed clusters and
70,778,880 calls.

[Order](positions.py) · [SQL hashes](inputs.json)
