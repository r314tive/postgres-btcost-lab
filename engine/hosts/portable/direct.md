# What would a direct boot tell me?

On the first of my six schedules in the [default guest](../README.md)
I lost 0.123 µs per completed call on Packed with six shared CPUs.
I saved time in the other five. The [second row](../tables/default/estimates.csv)
puts each client on the same CPU as its backend.

| Saved against unmodified PostgreSQL, µs | 1 | 2 | 3 | 4 | 5 | 6 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Six shared CPUs | −0.123 | +0.452 | +0.810 | +0.623 | +0.149 | +0.599 |
| Four pairs | +1.420 | +1.324 | +1.421 | +1.239 | +1.209 | +1.405 |

I'd like to try the same six schedules on a physical Linux boot.
I haven't done that yet.

## First run

Use an idle machine, an ordinary account and a new private directory.
Keep the usual kernel and power settings. For a trusted copy of the
[Ubuntu 24.04 x86-64 application](../ready/one.md), run

```sh
python3 -I -B btcost-ubuntu.pyz --kind direct --save "$HOME/run.zip"
python3 -I -B btcost-ubuntu.pyz --check "$HOME/run.zip"
```

The operator supplies the label. Use `guest`, `container` or `unknown`
for other setups. The program selects six CPUs, skipping known
sibling threads. If it can't find six, specify six allowed CPUs
with [`--cpus`](../ready/one.md). I prefer six different cores. Keep the CPU numbers,
kernel version and any CPU quota with the result.

The [source kit](../linux.md) also works with a local build.
[Save the records](../save.md) before leaving the machine.

## What I'd look at first

1. On unmodified PostgreSQL, move the four backends to the next
   CPU. Subtract the time with each backend on its client's CPU.
   Use Even. Check one connection with `SELECT 1` as well.
2. With four readers free to run on six CPUs, look at the
   [disagreement](../reading.md#scatter) between opposite orders.
   Compare it with four fixed pairs. Keep the allocator the same
   on both builds. Repeat with the original statement A.
3. On Packed, take unmodified time minus live time on six CPUs.
   Check the signs of all six savings and repeat on Even. In the
   separate rotations subtract the [cost of choosing](../costs.md)
   from the saving with a recorded answer. The first comparison
   already includes that cost.

I expect a smaller penalty for moving the backends than the
21.25 µs I saw here, and less disagreement with fixed pairs
than on six shared CPUs. I don't know if I'll save time on Packed.
A small penalty with noisy savings would still be informative.

## Compare

Use the same application on either machine to compare two saved
runs. For example, with one direct run and a guest run I use

```sh
python3 -I -B btcost-ubuntu.pyz --compare "$HOME/run.zip" guest.zip --save runs.html
```

Check the labels and ten program hashes. Each interval describes
schedules within one run. A second machine changes the processor,
memory and host load too. I wouldn't call the difference the cost
of virtualization.

To get closer to that question I'd run both settings on the same
physical machine. I'd keep the Linux version, programs and CPU
budget fixed, record both levels of CPU assignment, alternate the
order and repeat on fresh boots. That would measure this guest
setup on that host.

The ZIP contains a short `README.md` with the main results. For a
first discussion I'd share that after review. The underlying records
include machine details, timestamps and process IDs.
