# Six logical processors on six cores or three?

I gave six QEMU threads one logical processor each. On one boot I
used six cores. On another I used both threads of each of three cores.
I kept the same four connections and six CPUs inside the Linux guest.

With `idle=poll`, unmodified PostgreSQL took **90.3% longer** on three
cores. With the default idle setting it took **13.7% longer**.
I [expected](plan.md) at least 20% with polling and a smaller increase
at the default setting. The difference was 76.6 percentage points
over six schedules, with a 95% interval of 75.4 to 77.6.

![Change in stock time and saving on Packed. Each row joins the default and polling results for one schedule.](cores.svg)

## Did I save more?

On Packed, one reader got all 240 calls on code 7. The other three
got 720 calls on code 8 between them. I divided the time to the last
reply by 960. The times below are µs per completed call, averaged
over [six tables](../plan.md). D is default idle and P is polling.

Stock is unmodified PostgreSQL. Live includes deciding at execution
which index to use. I subtracted Live from Stock before rounding.

| | Stock | Live | Saved | 95% interval | Positive |
| --- | ---: | ---: | ---: | ---: | ---: |
| D6 | 27.512 | 27.548 | −0.036 | −0.207 to +0.178 | 2/6 |
| D3 | 31.291 | 31.159 | +0.131 | −0.025 to +0.280 | 4/6 |
| P6 | 6.030 | 4.777 | +1.253 | +1.229 to +1.278 | 6/6 |
| P3 | 11.474 | 9.159 | +2.315 | +2.195 to +2.444 | 6/6 |

With polling I saved an extra **1.063 µs** on three cores (0.938 to
1.187). I also took **4.382 µs longer** with the choice enabled.
Both happened in all six schedules. On a separate build the [price
of choosing over replay](times.md#how-much-did-i-pay-to-choose)
rose from 0.506 to 1.417 µs.

After seeing these times I divided the saving by Stock on each boot.
I saved [20.78% on six cores and 20.17% on three](tables/share.csv)
with polling. The change was −0.61 percentage points (−1.61 to
+0.39). The larger saving in µs came with a slower baseline.

## Which reader finished last?

On Stock with polling, the reader of code 7 finished last or tied
in 2,303 of 2,304 blocks on six cores and 2,302 on three. Linux
charged its backend 20.775 and 39.110 µs of CPU time per call on
that connection. Time in the run queue was 0.941 and 1.024 µs.
Polling used about six logical CPUs even with no clients.

I tried this after seeing [two speeds](../times.md#two-speeds) on
earlier boots. I checked the [Windows thread masks](../../affinity/method.md)
here. I didn't trace where the hypervisor ran the work. I don't know
what caused the earlier split or how much time I would save on a
[direct Linux boot](../../hosts/portable/direct.md).

[Times, controls and each schedule](times.md) · [Intervals](tables/estimates.csv)

## Check the records

I used four control boots and 24 timed boots in the [planned order](plan.md#order).
The timed runs covered 1,152 Workbench clusters and 283,115,520 calls.
All the path and count predictions matched. Each of the twelve
logical processors appeared three times per setting in the timed
runs. I kept all four boots of a schedule together for the intervals.

From this directory with Python 3.10+ and a full checkout, run

```sh
python3 -I -B check_cores.py
python3 -I -B plot_cores.py
```

[Default, six](d6/samples) · [Default, three](d3/samples) ·
[Poll, six](p6/samples) · [Poll, three](p3/samples) ·
[Allowed processors](core_masks.py) · [Host code](assign.py)
