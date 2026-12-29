# Where I ran the pairs

One Ryzen 9 9950X, 32 logical processors, Windows 11 Pro build
26300.10251. I ran QEMU 11.2.0 at below-normal priority with
[WHPX](https://www.qemu.org/docs/master/system/whpx.html).
The host was shared. I didn't pin the vCPU threads to physical cores.

I used the same read-only input disk for every boot and a separate
virtio serial port to return the records. There was no virtual NIC.
The relevant arguments were

```text
-accel whpx -m 11000 -smp 6 -display none -monitor none -serial stdio
-no-reboot -kernel vmlinuz-virt -initrd initramfs-virt
-cdrom alpine-virt-3.22.8-x86_64.iso -nic none
-append "console=ttyS0 modules=loop,squashfs,sd-mod,sr-mod,virtio_blk quiet"
```

I added `idle=poll` to the last argument on the poll boots.
I checked the command line and the kernel message about polling.
[Linux documents this option](https://www.kernel.org/doc/html/v6.12/admin-guide/pm/cpuidle.html)
and its possible effects on frequency. I used it in a temporary
guest. You don't need to set it to run the Linux comparison.

Linux 6.12.115-0-virt used `hyperv_clocksource_tsc_page`.
I unpacked the same Alpine user space on tmpfs, ran the tests
there as an unprivileged user and checked the inputs after copying.
I used GCC 14.2.0 and Python 3.12.16. PostgreSQL had 8 KiB pages,
256 MiB of shared buffers and [the same settings](../trial.py)
as before. Each group got fresh local connections.

[Guest inventory](default/samples/check/machine.json) ·
[Program hashes](default/samples/check/binaries.json) ·
[Earlier builds](../scaling/host.md)

## Boot messages

On each boot QEMU printed `Ignoring request for interrupt vector 0`
once and `Failed to set register 00002095, hr=c0350005` six times.
[The Windows header](https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/um/WinHvPlatformDefs.h#L188)
names this register `WHvX64RegisterTscDeadline`. The clock source above
and [the device used for timer events](https://github.com/torvalds/linux/blob/v6.12/arch/x86/kernel/apic/apic.c#L544-L553)
are separate. In [separate traces](../wakeup/README.md) all six devices reported
`Hyper-V clockevent` and no CPU advertised `tsc_deadline_timer`.
I didn't test a version of WHPX without these warnings.

On Alpine, initdb also warned about system locales. The tests use
`LC_ALL=C`. The empty pgbench cluster uses `--no-locale`.

## Host clocks

I sampled the Windows counters around each driver run, outside the
guest. [How I used them](reading.md#what-windows-saw).
For the published records I subtracted the initial system counters
of each boot and the first host monotonic timestamp of the entire
series. I checked that this preserved the measured differences.
The QEMU process counters start over with each boot.

## Other workloads

I found two useful comparisons in pgsql-hackers.
[Andres Freund](https://www.postgresql.org/message-id/20220617062456.ahbwho67m7c3lnr3@alap3.anarazel.de)
reported about 16% higher throughput when a single pgbench client
and the server shared a core in his test.
[Tomas Vondra](https://www.postgresql.org/message-id/293a4735-79a4-499c-9a36-870ee9286281@vondra.me)
saw little change with `idle=poll` in an index prefetching experiment
with I/O workers. Neither ran this workload.

The Linux [guest polling notes](https://www.kernel.org/doc/html/v6.12/virt/guest-halt-polling.html)
describe how polling can avoid an interrupt or VM exit. They discuss
a bounded polling driver. Here I changed the guest boot option. I
didn't count VM exits.

## Input hashes

```text
c685be563d0e139596a8aa9ddb6be7236e205ab104b89a69a7798d1b319d11bc  qemu-system-x86_64.exe
8ce908a8cb28d55adcacacf8a16609fa400e07a8826f0084ae5b13b8cb91b9ab  vmlinuz-virt
e0e1b8ea4612f065cfc4c475c69e846d52039f2a08609d2205b882cb413c6ac2  initramfs-virt
93ccf2243ee4fc19c78063774f92ff3d328390bae76bda5bfeaf42db46ce5059  alpine-virt-3.22.8-x86_64.iso
```
