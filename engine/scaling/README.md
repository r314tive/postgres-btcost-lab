# Which reader finishes last?

I got different answers when I repeated the [four-reader test](../readers/README.md).
I kept the same twelve update histories and tried one to twelve
readers on [six guest CPUs](host.md).

Of the 960 lookups in each block, 240 use key 7. With four readers I can
give each reader 60 of those calls or give one reader all 240.
The block ends when the last reply arrives.

| Four readers, µs per completed call | Even | Packed |
| --- | ---: | ---: |
| Unmodified PostgreSQL | 25.651 | 27.556 |
| Same plan, reuse batch memory | 25.731 | 27.595 |
| Reuse and [two thresholds](../rules/README.md) | 25.705 | 27.215 |
| Saved by choosing an index | +0.026 | +0.380 |

The thresholds saved more when one reader had all 240 calls.
The difference was +0.354 µs, or 1.38% of the even baseline.
My [95% interval](reading.md) was −0.081 to +0.705. I'd leave
the [original question](protocol.md) open.

I repeated the comparison after [changing how the guest waits
for work](../hosts/README.md). [Linux instructions](../hosts/linux.md).

I still finished [sooner with the even mix](tables/loads.csv).
With the thresholds, packing the calls took another 1.510 µs per
completed call.

![Savings at one to twelve readers and the interval for the difference between mixes](readers.svg)

[Against unmodified PostgreSQL](results.md#how-many-readers) · [Training cost](results.md#at-100-million-calls) · [Change the comparison offline](readers.html) · [All tables](tables.md)

## Why did the answer move?

In the [two earlier runs](finish.md) the reader on key 7 finished
last in 218 of 288 blocks and then 219. The time saved up to
that reader's finish went from +0.925 to −0.136 µs per call.
I saw a similar shift with the original plan on both builds.

I checked the plan before timing. The thresholds chose the second
index on the same seven histories in every run. On the other five
they kept the original scan.

In run 3 I got −3.371 µs for the [first pair of blocks](first.md)
and +0.257 for the next three. I kept all four. I could see a large
gap between the last and the average finish even on unmodified
PostgreSQL, with both statements using the original scan.

I tried four readers on four CPUs. First I let them share the CPUs.
Then I gave each client a CPU to share with its own backend.

![Change in saving in six runs on four shared CPUs and with one CPU per connection](pairs.svg)

With four shared CPUs I got −1.46 to +2.95 µs. With the pairs
fixed I got +0.79 to +0.91. The estimate was much steadier.
I couldn't tell from these six runs whether pinning increased
the average benefit of choosing an index.

[What changed at four readers?](variation.md) · [Time at the barrier](results.md#the-last-reply) · [A prediction from one reader](prediction.md) · [How close it came](errors.md)

## Check the numbers

Run these in this directory with Python 3.10 or later.
[four.py](four.py) reads the parent clocks directly from the
[Workbench records](runs/README.md). It checks the two server hashes
and requires all six runs. The checks run offline.

```sh
python3 -B four.py
python3 -B predict.py
python3 -B rebuild.py
python3 -B -m unittest -q
```

[Run it again](replay.md) · [Earlier runs](previous.csv) · [Plan checks](previous-cases.csv)

## Separate checks

- [What if I exchange two backends?](../placement/README.md)
- [What if I already knew which index to use?](../price/README.md)
- [What if I give every statement the same positions?](../rotation/README.md)
- [Can I see it without an index?](../roundtrip/README.md)
- [Why four?](../masks/README.md)
- [Can I keep four connections and use fewer clients?](../sockets/README.md)
