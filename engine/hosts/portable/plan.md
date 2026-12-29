# Can I repeat it with the same programs?

I built PostgreSQL and Experiment Workbench in an x86-64 Ubuntu 24.04
user space. I want to carry [the files](../ready/README.md) to a
second system without a build or a download there.

I have already run the [source kit](../linux.md) on that user space
under an Alpine kernel. I also looked at the
[earlier six pairs](../README.md). On Packed with paired clients
and backends the rule saved more with polling, but the live calls
took longer.

## What I'll check

Keep the guest's default idle setting. Try the package in two
fresh guests. The first uses the same Alpine kernel. For the second
I'll try the Ubuntu [generic image](https://packages.ubuntu.com/noble/linux-image-generic)
in a RAM filesystem. Both use WHPX. Neither is a direct Linux boot.

I've started the first run. I checked the controls and progress,
but haven't seen its timing report. I haven't booted the second.
I expect these three differences to be positive on each complete run.

1. Unmodified time with four readers free to run on six CPUs minus
   unmodified time with each client and backend sharing a CPU, on Packed.
2. Unmodified time minus live time on Packed with those pairs fixed.
3. [Disagreement](../reading.md#scatter) at four readers on six
   shared CPUs minus disagreement with the pairs fixed. Use B and
   the same allocator on both builds.

Show the same three differences on the earlier source run separately.
Keep all six schedules within each boot and list their signs.
For context include Even, the allocator control and the original
statement. Keep the [cost over replay](../costs.md) on six shared
CPUs separate. The live times already include the decision.

## Checks

Use the same ten program hashes, CPU list `0,1,3,4,6,7` on eight
vCPUs, query schedules and paths. Keep the control records out of
the estimates. Check all records and regenerate the report off the
guest. Keep the same warm block clock, elapsed time to the last
reply divided by 960. The clock excludes arranging CPU affinity.

One boot per setup checks a transfer. It won't tell me the effect
of changing the kernel, or how much time I'd save on a physical host.
