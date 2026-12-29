# Which part of a wakeup takes time?

In two [control boots](../hosts/protocol.md), moving a pgbench client
away from the CPU running its backend cost about 74 µs on `SELECT 1`
with the usual settings. With `idle=poll` the gap disappeared. I also
saw the six idle vCPUs keep six host CPUs busy.

I'd like to locate that time inside a Workbench run. My first guess
is that much of it precedes the target appearing on a run queue.
A run-queue counter alone could miss it.

## One block at a time

In a separate disposable guest, trace a block on Even with statement B
in the third pair. The block still has 960 calls. Use one reader on one
CPU or on separate CPUs. With four readers keep Together, Half and
Across. Check unmodified PostgreSQL and the two thresholds, once on
`long` and once on `drift`. These include taking the second path and
going back to the original one.

Use the first [placement schedule](../hosts/workload.py) and the
same binaries. Put the trace boundaries outside the client's clock.
Check replies and plans as before. After a short pilot use two pairs
of boots, default then poll, poll then default. This is a diagnostic.
Keep it out of the elapsed-time estimates.

## Line up the events

Use the Linux [scheduler events](https://github.com/torvalds/linux/blob/v6.12/include/trace/events/sched.h#L156-L169)
on [the monotonic clock](https://www.kernel.org/doc/html/v6.12/trace/ftrace.html).
Match the client and backend by the IDs in the Workbench record.
For a wakeup by one of those two processes of the other, look for

1. `sched_waking` in the process doing the waking.
2. `sched_wakeup` with its partner runnable.
3. `sched_switch` to that partner.

For one reader, take the union of intervals from the first to the
third event inside the block. Show the part before the second event
and the part after it. Don't charge an overlap twice. Compare that
time per call with the difference in elapsed time between separate
and shared CPUs. For four readers report each connection separately.
Check the [idle events](https://www.kernel.org/doc/html/v6.12/trace/events-power.html)
on the target CPU too.

Check for overruns, missing markers and ambiguous matches. Give
the number of matches each way. A request can reach a process
that's already running. Don't assume one wakeup per query.

Tracing can change timings and the order in which the processes run.
The events are in the guest. They can't time a VM exit or tell me
where the host scheduled a vCPU.
