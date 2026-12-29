# Reproduce the cost measurement

Start with the [same builds](../rules/README.md#run-it-again) on an
isolated Linux machine. Use an unprivileged user, six guest CPUs and
access to `/proc/PID/schedstat`. From this directory, skip the first
command if those builds are available.

```sh
bash ../rules/replay.sh /path/to/postgres /path/to/postgres-experiment-workbench /tmp/bt-r --build-only
bash run.sh /tmp/bt-r /tmp/bt-q
python3 -B check_price.py --lab /tmp/bt-q/lab --out /tmp/priced --details
```

Choose short, unused paths. I ran `run.sh` with `--controls` for s24
and s43 and then with `--resume` on the same output directory.

## The two servers

[run.sh](run.sh) uses the original kfixed and rebuilds PostgreSQL
in a copy of the source tree. [make_known.py](make_known.py)
takes the [kfixed patch](../rules/patches/kfixed.patch) and adds
[the diagnostic](known.c) to `nodeIndexscan.c`. The planner and
the B-tree code are the same in both builds.

On each connection [the client](price.c) prepares two statements
and gets a generic plan for each one. Statement A uses the original
plan. B, C and D execute the other statement. The name `btprobe`
enables the wrapper during planning. The name `btmemory` during
execution of that cached statement requests the recorded answer
on the diagnostic build. Both names enable batch reuse. On kfixed
both still run the usual decision.

On the diagnostic build I enable `btcost.price` after warm-up.
The next two EXPLAINs record the choices for versions 7 and 8.
A later execution that takes a different path fails the test.
In this fixture the version identifies the lookup. These answers
stay in one backend for the life of one test connection. The test
has no invalidation protocol for live data.

[check_price.py](check_price.py) checks the generic plan counts,
the plans before and after timing and the per-key counters. It also
counts the occasions on which the rule opened V and then used U.
[price_stats.py](price_stats.py) does the subtractions in the
[protocol](protocol.md). `--details` keeps the means over four
blocks alongside the complete archive.

After the first run I also grouped the single-key blocks by the
observed use of V. The first group takes V on every call. The second
sometimes opens V but always returns to U. The third never opens V.
I use all calls for each history, including those skipped after an
unsuccessful probe. The histories differ, so subtracting one group's
time from another wouldn't give the cost of a single probe.
