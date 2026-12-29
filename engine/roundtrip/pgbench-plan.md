# Can I see it with pgbench?

I got a [large difference](../placement/README.md#time-to-finish-the-block)
with a single reader on two CPUs. My test uses a C client, probes
two indexes and reads several scheduler counters. In the first
[unfinished test](stopped.md) even a Result node took more time
with the two ends of the connection on different CPUs.

I'll try a smaller example on unmodified PostgreSQL.

```sql
SELECT 1;
```

Use [pgbench](https://www.postgresql.org/docs/19/pgbench.html)
with one client, one thread and a prepared statement. Use a Unix
socket. Pin the server at startup and start pgbench on the same
CPU or the other CPU. Keep the CPU numbers fixed for 10,000 calls.
Use eight new pgbench processes in this order.

```text
same   other  other  same   other  same   same   other
```

Then put the server on the other CPU and reverse the roles of same
and other in that list. Check the postmaster's mask and the counts
in every report. Keep all the readings.

Run on the pairs (0, 1), (2, 3) and (4, 5) in the same six-CPU
guest. Use the same PostgreSQL installation in two settings.

- Run pgbench in a new Workbench cluster on the earlier s24 fixture.
  The two rows and the writer are still there. The statement touches
  none of them.
- Use [a new cluster](pgbench.py) with default settings, no tables
  of my own and no other client. This is the short example.

Start with Workbench on the first and third pair. Use the short
example first on the second pair. I expect the other CPU to take
more time in each direction in both settings. Compare the mean of
the four times. Divide a million by the TPS printed by pgbench for
each invocation. Also time the whole command, including startup,
affinity and disconnect, and divide by 10,000. Report µs per call.

I didn't vary the guest or measure where these CPUs ran on the host.
This is a check on the local round trip. There is no index choice
to charge for here.

## Repeat it

For the short check copy just [pgbench.py](pgbench.py). Use
Python 3.10 or later, a non-root Linux user with two allowed CPUs,
and PostgreSQL server tools including pgbench. Choose an unused
filename if you want to keep the reports.

```sh
python3 -B pgbench.py "$(pg_config --bindir)" --save example.json
python3 -B pgbench.py --check example.json
```

By default I use the first two allowed CPUs. Pass two CPU numbers
after the directory to choose them. The program runs initdb in a
private directory under /tmp, listens only on a Unix socket and
stops its own server. It takes no database address. The affinity
setting applies to the processes started by the test.

For the six Workbench clusters and the three empty clusters together,
use the [earlier installations](replay.md), six CPUs and a short new
directory. Start here.

```sh
python3 -B bench_run.py --run /tmp/bt-r /tmp/bt-short
python3 -B bench_run.py --file /tmp/bt-short/pgbench_runs.json
```

[bench_run.py](bench_run.py) substitutes the pgbench command for the
reader client in the s24 control. It runs the empty-cluster test
separately. Each pgbench invocation connects once.
