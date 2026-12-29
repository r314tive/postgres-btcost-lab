# Which reader finishes last?

The first [four-reader test](../readers/README.md) gave me a saving in
one run and a loss in another. I went back to the individual clocks.
This is the plan for the next measurement.

## The earlier runs

Each block started four readers and ended at the last reply. Let `s`
and `f` be the four start and finish times measured from release, and
`T` the time at the parent.

```text
T = mean(s) + mean(f − s) + (max(f) − mean(f)) + (T − max(f))
```

The third term is how far the last reader finished behind the average.
The second term measures elapsed time inside the loops. It includes
waiting. For each median in the original comparison I took the components
of the two middle clusters, sorted by their mean block times.

| Contribution to the change in saving, µs/call | First | Repeat |
| --- | ---: | ---: |
| Mean start | +0.0004 | +0.0005 |
| Mean time inside the loops | +0.149 | −0.257 |
| Last finish minus mean finish | +0.773 | +0.597 |
| Time to collect the last reply | −0.003 | +0.002 |
| Total | +0.920 | +0.342 |

The gap contributed a positive amount both times. The contribution from the average reader
changed sign. The [plans before timing](previous-cases.csv) agreed on
the index in all 12 histories. I can't tell from those clocks alone
whether the workers ran or waited.

[Recalculation](previous.py) · [All components](previous.csv) · [Original comparison](../readers/protocol.md)

## Hold the work fixed

Use the [same twelve histories](../readers/prepare.py), five servers
and query. Each block contains 960 synchronous calls in autocommit on
local sockets. Key 7 accounts for 240 calls. Give each reader the same
amount of work. Vary only the distribution of the two keys within a
given reader count.

| Readers | Calls per reader | Key 7, evenly spread | Key 7, packed, nonzero counts |
| ---: | ---: | ---: | --- |
| 1 | 960 | 240 | 240 |
| 2 | 480 | 120 | 240 |
| 3 | 320 | 80 | 240 |
| 4 | 240 | 60 | 240 |
| 6 | 160 | 40 | 160, 80 |
| 8 | 120 | 30 | 120, 120 |
| 12 | 80 | 20 | 80, 80, 80 |

Move the first busy reader between pairs. At one reader the sequences
are identical. Also run blocks with just key 8 and just key 7. The
first is a check on the cost of a decision with no useful switch.

## Compare

A is the original plan. B may choose the version index. On native
and kpool these are two copies of the original plan. kpool reuses
memory for a B-tree batch. The three rules use that same storage.
They differ in [when to look and when to switch](../rules/protocol.md).
I kept the same PostgreSQL revision, patches and fitted constants.

Use the same protocol as before for warmed statements. Give each mode
its own connection on each worker. Prepare both statements, warm up
and check their plans. Time four blocks per mode and statement. Reverse
the roles in the ABBA BAAB sequence in alternate epochs for each history.
Rotate the modes and change the order of the reader counts. Use the same
order on all builds for a given history and epoch.

For one schedule take the mean of the four B blocks. Match the schedule
with its reverse and give the 12 histories equal weight. The primary
comparison is still at four readers. A positive D means that the saving
from the two thresholds was larger with the work on key 7 concentrated.

```text
S = elapsed(kpool) − elapsed(kfixed)
D = S(packed) − S(even)
```

Report µs per completed call and D as a percentage of kpool on the
even mix. The timer includes starting the workers, the decision,
a rejected probe, getting and checking the row and waiting for the
last reply. Connection setup and plan preparation are separate below.

Run six epochs. Each has a fresh shuffle and its reverse, one new
Workbench cluster per entry. Use the mean over the six epochs so
that the parts of the time add up. Show all six estimates. Enumerate
all 46,656 ordered draws of six whole epochs with replacement, keeping
builds, histories and reader counts together. Take the central 95%
range. Keep the 1% cutoff and require the interval to exclude zero
in the same direction. Otherwise leave the question open. This describes
variation over these runs. Six epochs give limited information about
other times and machines.

Use the median over the twelve clusters per history as a sensitivity
check. Also subtract A from B inside each cluster and check A alone.
The other reader counts, comparisons with native, CPU measurements,
interventions and fresh connections are secondary.

## Change the scheduling conditions

At four readers repeat the two mixes on native, kpool, kfixed and kplus.
Keep the client and PostgreSQL on the same six-vCPU guest.

| Condition | Allowed CPUs for the four local clients and backends |
| --- | --- |
| Wide | Six, shared |
| Four | Four, shared |
| Paired | The same four, one CPU per client and its backend |
| Two | Two, shared |
| Long | Six, shared, 3,840 calls per block |
| Plain | Six, shared, no scheduler counters |

Rotate the CPU subset and condition order. Change affinity only for
these clients and their own PostgreSQL sessions. Compare Four with
Paired to vary placement at the same CPU count. My prediction is
less time waiting to run with Paired. If the last-reader effect is
mostly start-up noise, it should shrink per call in Long. Plain
checks whether reading the counters between blocks disturbed the timing.

For each worker and its backend read the three
[Linux scheduler counters](https://docs.kernel.org/scheduler/sched-stats.html)
before release and after the last reply. Report CPU time and runnable
queue time separately. They do not measure all waiting and can overlap
across processes. Never add them to the wall time. Time the cost of
reading the counters separately too.

## Start with a new connection

Use 1, 2, 4, 8 and 12 readers. Start with workers ready but disconnected.
Give each worker one connection and one prepared statement. Include
connect, prepare, all calls with result checks, deallocation, disconnect
and the barrier. No warm-up, EXPLAIN or scheduler counters inside this
test. Use 960 calls per block, both mixes and four repetitions of each.
Use native, kpool, kfixed and kplus.

For both connection lifetimes show the time saved at 100 million
calls if the measured rates held. Charge the earlier
[training interval and fit](../confidence/tables/training-cost.json)
once to kplus and the additional calibration to klinear. Do not
charge for the research, compiling PostgreSQL or running the test
suite. I chose the thresholds after earlier experiments.

## Stop

Check s24 and s43 before the timed runs and exclude them. Use six
orders with their reverses for each experiment. Retain every completed
block, including stalls. Stop and diagnose a broken plan, wrong reply,
incomplete schedule or clock error. Keep the old records if the client
needs a correction. Don't add rounds based on the observed saving.
