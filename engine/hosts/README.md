# How much changes if a guest CPU stays awake?

[What I'm testing](protocol.md) · [Earlier placement test](../placement/README.md)

I saw a gap between running a client on the same CPU as its PostgreSQL
backend and moving it to another CPU. I can vary how a Linux guest
waits for work. Both runs still use a virtual machine.

## Check the records

I saved [the short controls](default/samples/check) and
[the first full pair](scatter-plan.md). From this directory run

```sh
python3 -B -m unittest -q
python3 -B readback.py default/samples/1
python3 -B readback.py poll/samples/1
```

The first pair has 70,778,880 measured Workbench calls.
I checked the same five server hashes and the same paths on both boots.
One pair is too little to estimate repeatability. The short controls
are separate from all six pairs.

## Try it on Linux

Use an unprivileged user on an idle, disposable x86-64 machine.
Allow six CPUs, local sockets, a free loopback port 15633, access
to `/proc/PID/sched` and `schedstat` and permission to set affinity
for your own processes. Use short, new paths on a private executable
filesystem. I use the [same two source revisions](../rules/README.md#run-it-again)
and the [same diagnostic build](../price/replay.md).

From this directory, with those checkouts and the Go modules in cache,
run the controls first. Replace `0-5` with six allowed CPUs.

```sh
bash ../rules/replay.sh /path/to/postgres /path/to/postgres-experiment-workbench /tmp/bt-r --build-only
taskset -c 0-5 bash ../price/run.sh /tmp/bt-r /tmp/bt-q --controls
python3 -B run.py /tmp/bt-r /tmp/bt-q /tmp/bt-c
python3 -B readback.py /tmp/bt-c/samples/check
```

The last two commands check 16 Workbench clusters and a separate
pgbench run. Keep these out of the estimates. To repeat all six
schedules, including a fresh set of controls, use a new directory.

```sh
python3 -B run.py /tmp/bt-r /tmp/bt-q /tmp/bt-h --round all
python3 -B readback.py /tmp/bt-h/samples --all
```

I use six allowed CPUs, skipping known sibling threads by default.
Pass `--cpus 0,2,4,6,8,10` to pick six explicitly. Numbers refer to
the current Linux instance. Each schedule includes shared and pinned
groups. The script changes affinity inside its process tree only.

The default label is `unknown`. Add `--kind direct` to `run.py` only
if you know Linux booted on the hardware. Use `--kind guest` or
`--kind container` where appropriate. I keep
[the operator's label and the available hints](machine.py) separate.
Missing hints don't establish a physical run.

The [reader](readback.py) checks the source, schedules, builds,
plans, calls, counters and CPU masks. It doesn't need PostgreSQL
installed. Keep the `samples` directory. The raw files include CPU
and kernel details, process IDs, timestamps and Workbench receipts.
Review them before sharing. Nothing is uploaded.
