# Two insert orders

I [fixed an ambiguous sort](pilot.md) before the timed runs.
The [plan](plan.md) calls for the same rows, indexes and key
order, with the matching rows closer together on one copy.

These are controls. Each row covers four PostgreSQL builds
on each of two [guest idle settings](../../hosts/lab.md).
I counted the different heap pages by tuple location after
the queries finished.

| Matches | Updates | Spread | Close |
| ---: | ---: | ---: | ---: |
| 32 | 473 | 22 | 1 |
| 84 | 715 | 29 | 2 |

I checked the visible values in each of the 32 Workbench
clusters. Codes 7 and 8 stayed at (0,7) and (0,8).
I kept the controls separate from the six timed schedules.

To check them without a server, from `engine/matches` run

```sh
python3 -I -B heap_order.py layout/default/samples/gcheck --read
python3 -I -B heap_order.py layout/poll/samples/gcheck --read
```

[Default](default/samples/gcheck) · [Poll](poll/samples/gcheck) ·
[Run on Linux](linux.md)
