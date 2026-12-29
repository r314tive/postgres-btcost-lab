# Where I ran it

A single QEMU guest with WHPX on a shared Windows host, six vCPUs
and 11,000 MiB assigned to the guest. I used Alpine 3.22.8 x86-64,
Linux 6.12.115-0-virt, GCC 14.2.0 and Python 3.12.16. The guest used
`hyperv_clocksource_tsc_page`. Its data directories were on tmpfs.
CPU numbers in the records are relative to the guest.

The five PostgreSQL programs and Workbench have the
[same hashes as the single-reader repeat](../rules/repeat/platform.txt).
I used [these server settings](../trial.py) with a local socket in
each disposable cluster. I turned off autovacuum, JIT and synchronous
commit and used 256 MiB of shared buffers. All reader traffic stayed within the guest.
The server and the C client shared those six CPUs.

```text
182da62bdf781e516405dd500d6a4b5d5b0990a4ad6878a7179fd439adac059b  scale
7efdb487140cc9ccaece8cdf3d7e698cd416c715b22b71ac06cfe2a819337dc0  libpq.so
9e1bb82bf8d70f9c1dca9cf8b42b90533fd66862c78a5c4491377dfe9d7fa47f  pgworkbench
```

I used the same guest for the [placement test](../placement/README.md),
[path replay](../price/README.md), the [window test](../roundtrip/README.md),
the [CPU masks](../masks/README.md), the [rotation](../rotation/README.md),
[pgbench](../roundtrip/pgbench.md) and the [four sockets](../sockets/README.md).
Path replay and rotation use the same extra
[diagnostic server](../price/tables/binaries.json). Here are the
hashes for the separate clients.

```text
0360083394230490c37d9858e796ebcd050239905b01d0f0b9511f531ebdbcaf  place
9e50176c809a6d1b34391558beb7b5add1e15f4d54aad7364aa0445447f9e16d  price
8bccdc5cae05e30d1f3c8a200b1059573e8e33512f081cbee9345c96e9b9b25f  turns (first, stopped)
dd556ad58dff4272e46b389d703b75cad5fb70f47fc3523e6dea1e8073d2ec54  turns (repeat)
b421f221432fe2e2f3d0c4209aab32ac31ed5074e7836b1b83b1f7edb7a10faa  masks
fcd19fcf1da3cdd6c47af93004d759911b7be09bd25019330fc7ab0d8ec31699  rotate
8de30898748bb646318a9ea37ee85960b7b2495feca9b050711e65048f446789  pgbench
82aea0b48d590c0e9d39164e75e9556fd52b538619f393f2641acf5be5fefc37  sockets
```

The reader tests sample `/proc/PID/schedstat` before releasing the workers and
after collecting their replies. Those readings include boundaries
and omit blocked time. The elapsed time uses `CLOCK_MONOTONIC`.
I copied new Workbench records out of the guest about every 150
seconds. Those copies and other work on the host could affect timing.

The results describe these local clients, these twelve histories
and this machine. A remote client would have a different
round trip. I made no measurement on dedicated hardware.
