# What I count

Each [schedule](protocol.md) has two parts. Each starts 96 Workbench
clusters. I run both on one boot and repeat the same schedules on
the next boot. Each build sees the same twelve update histories
in both orders. The two shorter sets with eight clusters each are
checks. [How to run it](README.md#try-it-on-linux)

## One setting

[estimates.csv](tables/default/estimates.csv) gives the mean, the
two ends of the interval and the six observations. All times in
that file are microseconds per completed call. Co-location, stability
and last-finisher columns are fractions. Migration counts are per call.
I time a block from
release to the last reply and divide by 960. This is the reciprocal
of the block's throughput. It isn't the latency of an individual call.

### Placement

I kept [the assignments](../placement/protocol.md). `three` replaces
the one reader free to move. The CPU numbers rotate with schedule
and history.

| Group | Readers | Where the two ends of the socket can run |
| --- | ---: | --- |
| one | 1 | Same CPU |
| apart | 1 | Different CPUs |
| three | 3 | Any of six |
| wide | 4 | Any of six |
| four | 4 | Any of four |
| together | 4 | One pair per CPU |
| half | 4 | Exchange the backends of C and D |
| across | 4 | Move every backend to the next CPU |

`native` is the unmodified server. `kpool` uses the same batch
allocator as both selectors. `kfixed` uses the two thresholds.
`kplus` uses the earlier confidence table. I time B on each.
`stock` is native minus kfixed. `rule` is kpool minus kfixed.
`table` is native minus kplus. `control` repeats the rule comparison
on the original statement A. `within` is A minus B on kfixed.

The live results include inspecting the first scan, considering
the second and returning to the first when the rule declines.
I keep that work in the clock. [training.csv](tables/default/training.csv)
also shows the result at 100 million calls if I charge the
[earlier training and fit](../confidence/tables/training-cost.json)
once to kplus. I didn't fit the table again. I assign no fitting
charge to the thresholds. I picked them after seeing earlier examples.

`cross4` subtracts Together from Across. `split1` subtracts One
from Apart. In each case I use unmodified PostgreSQL on Even first.
The wall time, guest CPU time and time waiting on a run queue are
different readings. The latter two add time over processes.

### Scatter

Within each schedule, history and order I compute the saving from
kpool to kfixed on Packed minus the saving on Even. Call this change
`D`. Then I pair the two orders of the same history.

```text
change  = mean of D over 12 histories and two orders
scatter = mean of |D forward − D reverse| over 12 histories
```

`orders.csv` retains each pair. The suffix B is the comparison with
the live rule. A is the same calculation with the original statement.
The order reverses the sequence of clusters. I can't separate order
from changes on the machine between the two measurements.

### Rotations

Only four readers, all six CPUs allowed. Besides Even and Packed,
these runs have two checks using just key 7 or just key 8. I keep
[all four assignments](../rotation/protocol.md) and average them
inside each cluster. The live time T is the mean of B and D. On a
separate diagnostic build, C uses one of two recorded answers.
It still pays for that lookup, the wrapper and opening the first scan.

| Column | Difference | Build |
| --- | --- | --- |
| gross | A − C | Diagnostic |
| cost | T − C | Diagnostic |
| net | A − T | Diagnostic |
| control | T − C | kfixed, three live arms |
| adjusted | cost − control | Both |
| duplicate | B − D | kfixed |
| within | A − T | kfixed |
| against_stock | T native − T kfixed | Original and live |
| against_pool | T kpool − T kfixed | Same allocator |

For the first three rows, gross minus cost equals net before rounding.
Subtracting the cost from a live result would charge it twice.
The adjusted estimate is a sensitivity check. I use `within` as the
comparison on one connection without the diagnostic.
`histories.csv` shows each case. `decisions.csv` gives the number of
probes, paths accepted and paths abandoned on the diagnostic build.

### Checks on the last five pairs

I added [two comparisons](scatter-plan.md) after seeing pair 1.
`components.csv` splits disagreement by time in the average loop,
gap to the last finish, release and collection. The `even` column
includes the minus sign from subtracting Even. The four terms starting
at `hot_start` divide the Packed contribution at four readers only.

`exchange.csv` keeps the same rotation measurements but exchanges
the original statement times between orders. The `change` in saving
stays fixed. Positive `reduction` means there was less disagreement
using statement times from the same cluster. The live comparison is
A against the mean of B and D. The duplicate comparison uses B and D.
I leave both out of the primary estimates.

### pgbench

Two starts of the same fresh cluster, each time with a different server
CPU. [The command](../roundtrip/pgbench.md) uses one client, the
prepared protocol and `SELECT 1`. The main clock comes from pgbench
TPS. The suffix `startup` includes launching pgbench. These calls
don't enter the Workbench totals.

## Two settings

For [the paired runs](tables/pairs.csv), subtract poll from default
inside each pair. Positive `removed` means the metric was lower
with polling. For a saving, that means the saving **fell**.
`omit_min` and `omit_max` leave out each pair once. `positive`
counts strictly positive differences.

I resample [six complete pairs](../scaling/reading.md), including
all 46,656 ordered draws with replacement. For the fraction removed
I take the difference of the means divided by the default mean on
each draw. I only show that fraction if all six default denominators
are positive. It can exceed 100% if the sign changes.

I added two checks after the controls, before seeing a full timed pair.
`four_minus_three` subtracts scatter at three readers from scatter at
four, both on six shared CPUs. [relative.csv](tables/relative.csv)
expresses scatter and change as percentages of time on kpool, Even,
statement B in each setting. I recompute both denominators in each
draw. Their difference is in percentage points. This checks how much
the scale of elapsed time matters.

These intervals concern runs on one shared host. They don't measure
uncertainty across systems or account for the choice of workload.
[host_report.py](host_report.py) keeps comparisons across machines side by
side. I don't pair different hosts for inference.

## What Windows saw

The time in [processor.csv](tables/default/processor.csv) covers
each whole driver run, including fresh clusters, preparation, warm-up
and teardown. It excludes booting and the separate record audit.
I read the host counters when the console markers arrive. I compare
that span with the guest's own monotonic timer. These are coarser
boundaries than the ones around the query blocks.

- `qemu_s` adds the kernel and user times from
  [GetProcessTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes)
  on the QEMU process. Divide by elapsed seconds for `qemu_cpus` or
  by completed calls and convert to microseconds for `qemu_us`.
- `nonidle_cpus` uses kernel plus user minus idle from
  [GetSystemTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemtimes)
  over the same span. `other_cpus` is the residual after QEMU.
  It can include work on behalf of the guest.
- `off` is five seconds before launching QEMU. `idle` is six seconds
  after loading the guest and before running the test.

Neither counter measures energy. I can't assign all hypervisor work
to one process or split this CPU bill by query. The two driver runs
contain different mixtures of clients and servers. In the paired
table `windows,both` adds the wall or QEMU seconds for one of each,
without the intervals in between.
