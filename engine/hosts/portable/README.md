# Did the same programs run on Ubuntu?

I copied [one file](../ready/one.md) to a fresh Ubuntu guest.
It ran PostgreSQL and Experiment Workbench without a network or
a compiler. I took the records back to Windows. I got the **same
ZIP** from the original samples, including the eight tables and
the local page.

I ran the experiment three times. All three used Ubuntu 24.04
user space. I built from [source](../linux.md) in the first guest.
I used [a prebuilt package](../ready/README.md) in the second and
the Python zip application in the third.

| Run | Linux kernel | Four readers, Even | Packed | Packed, same allocator |
| --- | --- | ---: | ---: | ---: |
| [Source](source) | 6.12.115-0-virt | +0.211 | +1.258 | +1.546 |
| [Package](ready) | 6.12.115-0-virt | +0.189 | +1.204 | +1.172 |
| [One file](generic) | 6.8.0-163-generic | −0.131 | +1.249 | +1.443 |

These are µs saved per completed call against unmodified PostgreSQL.
The last column keeps the batch allocator the same. I gave each
reader 60 calls on key 7 (Even) or one reader all 240 (Packed).
All six CPUs were available to the clients and backends. I timed
each block of 960 calls to the last reply, including the decision.

I saved time on Packed on all six schedules in each run. With the
Ubuntu kernel I got 29.748 µs without the change and 28.499 with it,
a saving of 4.20%. On Even I saved time in three of six schedules.
The interval for time saved was −0.339 to +0.055 µs.

On the [diagnostic build](../costs.md) on Packed, I saved 1.898 µs
with a recorded answer. Choosing the path cost 0.636 µs over replay,
leaving 1.262. The live results above already pay for that choice.

The [fitted table](../../confidence/README.md) saved 0.350 µs on
Packed against unmodified PostgreSQL. At that rate I'd save 35.0 s
in 100 million calls and spend 357.1 s on the earlier training run.

In a [later run](../rounds/README.md#what-was-in-the-recovered-zip)
with twelve guest CPUs I used six of them again. I saved 0.244 µs
on Packed and lost 0.144 on Even. I changed the guest size, CPU
numbers and how I kept the records. I kept this run separate.

## Three predictions

I [wrote these down](plan.md) after looking at Source. I expected
positive differences for the Package and One file runs. Each mean
has **six positive differences out of six**.

| Difference, µs per completed call | Source | Package | One file |
| --- | ---: | ---: | ---: |
| Shared minus paired on Packed, unmodified | +22.017 | +21.902 | +21.602 |
| Saved against unmodified on Packed, paired | +1.295 | +1.383 | +1.512 |
| Disagreement on shared CPUs minus paired | +1.518 | +1.911 | +1.826 |

I paired each client with its backend on one CPU. With the Ubuntu
kernel, [disagreement](../reading.md#scatter) went from 2.711 to
0.885 µs. I used the same batch allocator on both builds.
[All six schedules](placement.csv)

## What I transferred

Each run used a fresh RAM filesystem, WHPX, eight vCPUs and
15,000 MiB. I used the default guest idle setting and CPUs
`0,1,3,4,6,7`. The ten program hashes, index paths and decision
counts matched. Each run has 1,152 timed clusters and 212,336,640
measured Workbench calls. I excluded the controls and pgbench.

I used Ubuntu Base 24.04.5, first with the Alpine kernel and then
with Ubuntu's generic kernel. The last run had 117 installed packages
and no network adapter. I saw the same [WHPX startup warning](../lab.md)
with eight messages about register 00002095. These runs check the
transfer. One boot per setup can't establish a kernel effect.
All three are guests. [What I'd compare on a direct boot](direct.md)

The one-file command took 7,921 s from start to saved ZIP on
this machine. The controls took 126 s, the six schedules with
the report 7,786 s and saving 8 s. The rounded parts omit startup
and cleanup. A separate ZIP check took 8 s. The final `/tmp/bt`
directory occupied about 614 MiB. Allow several GiB for working
files. [Times and hashes](transfer.json)

## Compare a local run

With the [one-file application](../ready/one.md) and a checkout,
you can rebuild the guest ZIP without starting PostgreSQL. From
the repository root, with the application and your own `run.zip`
in the current directory, run

```sh
python3 -I -B btcost-ubuntu.pyz --from-samples engine/hosts/portable/generic --save guest.zip
python3 -I -B btcost-ubuntu.pyz --compare run.zip guest.zip --save runs.html
```

I got this SHA-256 for `guest.zip` on Ubuntu and Windows.

```text
5362d1dc6591d8059d597218df5e6a60b0c99b14e40c20d7ec08a029a5670a07
```

## Checks

I ran shorter [offline](offline) and [download](fetch) builds.
The download build used another installation path and only the
Workbench executable matched. I left it out of the three runs.
The [package build](builder) matched all ten files.

I stopped the package between clusters under [Alpine](stop)
and [Ubuntu](stop_generic), then stopped the [application](stop_app).
The readers refused the partial results. The launchers rejected
the `direct` label in these guests and a repeated CPU number.
My first minimal Ubuntu image lacked `/dev/fd` for Bash. I fixed
the image and started over before timing any queries on that kernel.

I tried the [controls](short) again with 4 GiB of RAM and twelve
guest CPUs. I limited the program to CPUs 0, 2, 4, 6, 8 and 10.
It refused five CPUs. The usual controls took 114 s.
I reused the checked build for the
[second index controls](../../matches/linux.md) and two short
[pgbench tests](../../spare/ends/README.md). I didn't run the
six schedules with this memory limit.

I also used paths with spaces and Cyrillic letters. Ubuntu checked
the 188 files in the Ubuntu run, rebuilt the ZIP and compared two runs.
The rebuilt ZIP and comparison page matched my copies on Windows
byte for byte. My first shell check included progress lines on one
side. I checked the progress separately and repeated the controls.
[Files and clocks](short/receipt.json)

From the repository root, recheck these controls with

```sh
python3 -B engine/hosts/portable/check_short.py
```

To rebuild the three sets of tables offline in a complete checkout,
run this from the repository root.

```sh
python3 -B engine/hosts/portable/check_transfer.py
```

To print two of the runs side by side, run

```sh
cd engine/hosts
python3 -B host_report.py portable/ready --compare portable/generic
```

To check the ZIPs and the comparison page as well, start at the
repository root with the same application and new output paths.
I used this order.

```sh
python3 -I -B btcost-ubuntu.pyz --from-samples engine/hosts/portable/ready --save ready.zip
python3 -I -B btcost-ubuntu.pyz --from-samples engine/hosts/portable/generic --save generic.zip
python3 -I -B btcost-ubuntu.pyz --compare ready.zip generic.zip --save runs.html
python3 -B engine/hosts/portable/check_short.py --files .
```
