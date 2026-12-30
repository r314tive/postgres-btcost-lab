# How much changes if a guest CPU stays awake?

I pinned four local clients to four CPUs and ran one PostgreSQL
backend on each. Then I moved every backend to the next CPU.
On unmodified PostgreSQL this added **21.25 µs per completed call**.

I booted the same Linux guest with `idle=poll` and repeated the test.
Moving the backends now added **3.15 µs**. The gap shrank in all
six pairs of boots. My estimates of the saving from choosing an
index still varied between runs.

![Each line connects two boots on the same schedule. The placement gap fell in all six pairs. The disagreement fell in three.](boots.svg)

[Plan](protocol.md) · [Measurements](tables/pairs.csv) · [How I counted](reading.md) · [Host](lab.md) · [Try it on Linux](#try-it-on-linux)

## Moving the backends

I divided the time to the last reply by 960. The calls overlap.
One client sent one query at a time over a local socket.

| µs per call | Default | Poll |
| --- | ---: | ---: |
| Four clients, each with its backend | 5.693 | 8.130 |
| Same four CPUs, backends moved | 26.943 | 11.276 |
| One client with its backend | 15.513 | 27.451 |
| One client on a different CPU | 100.262 | 22.919 |
| pgbench SELECT 1, same CPU | 7.455 | 12.603 |
| pgbench SELECT 1, different CPUs | 81.569 | 9.552 |

Polling reduced the four-reader gap by 85.2% (95% interval 82.8 to
87.4%). Both sides moved. Sharing a CPU got slower. With a single
client even the order changed. The pgbench check used no index or
Workbench client.

Both runs used WHPX. I can measure sensitivity to the guest's idle
behaviour. I can't say how much of the delay would remain on a direct
Linux boot. With no queries running, QEMU used 0.01 logical CPUs on
average in the default guest and 5.99 with polling.

I also [traced the wakeups](../wakeup/README.md). In a separate
[test with two low-priority loops](../spare/README.md) it mattered
which guest CPUs I kept busy. I also [restricted the QEMU threads](../affinity/README.md)
in Windows with Linux back at the default idle setting.

## Choosing an index

I let the four readers and their backends use any of six CPUs.
I ran 240 lookups on key 7 and 720 on key 8. Each reader got 60
calls on key 7 (Even), or one reader got all 240 (Packed).

I compared the [two thresholds](../rules/README.md) with unmodified
PostgreSQL. Positive values are time saved, including the decision,
discarded work and any fallback.

| µs saved per call | Default | 95% interval | Poll | 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Even | −0.051 | −0.188 to +0.050 | +0.394 | +0.280 to +0.505 |
| Packed | +0.418 | +0.157 to +0.653 | +2.033 | +1.747 to +2.240 |

I saved 1.35% on Packed in the default guest and 18.05% with polling.
Even still finished sooner in both. The [paths](tables/default/paths.csv)
were the same. In a separate test, choosing at each call instead of
replaying the answer cost 0.765 and 0.666 µs on Packed.

[What I paid](costs.md) · [Change the comparison offline](compare.html)

## Repeating the test

I kept the batch allocator the same and subtracted the saving on
Even from the saving on Packed. I compared this change in two
opposite orders and averaged the absolute differences.

| Disagreement, µs per call | Default | Poll |
| --- | ---: | ---: |
| Three readers on six CPUs | 0.500 | 2.774 |
| Four readers on six CPUs | 2.281 | 2.429 |
| Four, original plan on both builds | 1.886 | 2.518 |

At four readers the difference between settings was small compared
with the variation across pairs. Default minus poll was −0.148 µs
(−0.956 to +0.556). The jump from three readers to four disappeared
because the three-reader result got less repeatable.

[Which reader accounted for it?](technique.md) · [All six pairs](tables/relative.csv)

## Try it on Linux

[Download the source kit](https://raw.githubusercontent.com/r314tive/postgres-btcost-lab/main/engine/hosts/btcost-linux.tar.gz)
and check [the requirements](linux.md). Use a non-root account,
six CPUs and a fresh path. Keep the kernel settings unchanged.

```sh
tar -xzf btcost-linux.tar.gz
cd btcost-linux
sha256sum -c SHA256SUMS
bash engine/hosts/linux.sh /tmp/bt --fetch
```

This builds the pinned programs and runs the controls.
[Run all six schedules](linux.md#run-all-six-schedules) to get
a local HTML comparison and the records behind it. Use `--kind direct`
only for a known physical boot. Nothing is uploaded.

[Three runs on Ubuntu](portable/README.md) ·
[What to compare on a direct boot](portable/direct.md) ·
[Save each schedule](rounds/README.md) · [Recover the ZIP from Git](rounds/README.md#from-the-repository) ·
[Save and recheck a run](save.md) ·
[Carry one file to Ubuntu](ready/one.md) ·
[Checked build](ready/README.md) · [Existing checkouts](build.md) · [Just SELECT 1](../roundtrip/pgbench.md)

## Check the records

I used 2,304 fresh Workbench clusters and 424,673,280 measured calls.
Two control boots and pgbench are separate. From this directory in
a full checkout, run

```sh
python3 -B -m unittest -q
python3 -B boot_pairs.py
python3 -B boot_plot.py
python3 -B compare_page.py
python3 -B kit.py
```

This rebuilds the estimates offline. The records include the Linux
samples and host counters for [default](default) and [poll](poll).
[Intervals](reading.md#two-settings) use six whole pairs.
