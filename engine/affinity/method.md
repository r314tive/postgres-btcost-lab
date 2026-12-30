# Which thread did I change?

I used [the earlier input disk and guest](../hosts/lab.md).
For these runs I passed `-serial mon:stdio` in place of
`-monitor none -serial stdio`. This let the parent process
read the [QEMU monitor](https://www.qemu.org/docs/master/system/monitor.html)
over [the same pipe](https://www.qemu.org/docs/master/system/mux-chardev.html)
as the serial console.

I ran `info cpus` twice, at login and after preparing the guest.
I required the same six Windows thread IDs in guest CPU order.
I kept the handles open until the process exited. I checked the
owner before changing a mask and again on each reading.
The other QEMU threads kept their original settings.

[Host code](win_threads.py) · [Masks and order](labels.py) ·
[Input hashes and topology](image.json)

## Six processors

On this host Windows reported
[one socket and sixteen cores](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getlogicalprocessorinformation).
Each pair of consecutive processor numbers belonged to one core.
The two L3 groups were 0–15 and 16–31. I picked one logical
processor on each of six cores in one group. I used the other
group on the next schedule.

I read all six masks first. On Any I left them alone. On Set
and Pin I [changed the masks](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadaffinitymask)
once, before the idle check. I didn't reserve the cores.
Other work on the host could still run on them.

For example, the Set mask on the first schedule is 21,840.
Its set bits are 4, 6, 8, 10, 12 and 14. The six Pin masks
are 16, 64, 256, 1,024, 4,096 and 16,384. On the sixth
schedule the first Pin mask belongs to processor 30.

## What the counters cover

I recorded [the allowed processors](https://learn.microsoft.com/en-us/windows/win32/api/processtopologyapi/nf-processtopologyapi-getthreadgroupaffinity)
and [kernel plus user time](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadtimes)
for each thread at ten points. I sampled before and after the
assignment, after the idle check, around each of the three drivers
and at the end. I didn't sample individual queries in Windows.

In [processor.csv](tables/processor.csv), `wall_s` is elapsed
time on the host. `qemu_s` includes the other QEMU threads.
`vcpus_s` is the sum for just these six threads. The driver
rows include setup and checks. The time in the first two
drivers includes starting the temporary clusters.
[Stage times](tables/stages.csv)

I added the two Workbench drivers on each boot. Each starts 96
clusters. Together they measure 35,389,440 calls. I excluded the
three short boots and all the pgbench runs from these means.

| Seconds per boot | Any | Set | Pin |
| --- | ---: | ---: | ---: |
| Elapsed | 1,356.6 | 1,223.0 | 1,198.4 |
| QEMU CPU time | 3,453.2 | 3,100.7 | 2,988.4 |
| Six vCPU threads | 3,445.4 | 3,093.7 | 2,980.9 |

The two drivers finished sooner on Pin than Set on all six
schedules. They took 24.7 s less on average (19.1 to 30.0).
I measured this between the boundaries above. I didn't include
booting the guest or changing the masks.

The choice of indexes and the number of openings matched
between the three settings. I also charged the
[earlier training run](../confidence/tables/training-cost.json)
once to the fitted table. At 100 million Packed calls the two
thresholds saved 42.3, 42.9 and 26.7 s against unmodified
PostgreSQL on Any, Set and Pin. The fitted table lost 330.9,
333.2 and 328.2 s after the 357.1 s charge.

To regenerate `training.csv` and `decisions.csv` in a new directory,
run this from `engine/affinity`. Substitute `set` or `pin` for `any`
and pick a new output directory for each run.

```sh
python3 -B ../hosts/host_report.py any/samples --out any-report
```

The masks say where Windows allowed each QEMU thread to run
at the points I checked. They don't say which physical processor
executed a given instruction in WHPX. I didn't track migrations
on the host. Migrations in the guest are a separate measurement.
