# Which reader finishes last?

I got a different answer when I repeated the
[four-reader experiment](../readers/README.md).
The first time, concentrating calls on one reader improved the
saving from two thresholds by 0.920 µs per completed call.
The second time I got 0.342 µs and the interval included zero.

I split the time at the barrier into four parts. The gap between the
average and the last finish contributed +0.773 and +0.597 µs. The
contribution from the average time in the loop changed sign.

[Clocks and protocol](protocol.md) · [Earlier runs](previous.csv) · [Histories](previous-cases.csv)

## One to twelve readers

I fixed the SQL and order before timing. Most blocks contain 960
calls. I also change CPU placement at four readers, try longer blocks
and measure new connections.

[Inputs](inputs.json) · [Calculations](reading.md) · [Workbench records](runs/README.md) · [Run it again](replay.md)

```sh
python3 -B previous.py --verify
python3 -B study.py
python3 -B rebuild.py --check 01
python3 -B four.py
```

[four.py](four.py) reads the parent timers directly without importing
the analysis code. I will compare the six epochs together. Each complete epoch has
312 clusters and 42,762,240 timed calls.

[Why did the third run change sign?](order.md) · [A prediction from one reader](prediction.md)

## Separate checks

- [What if I already knew which index to use?](../price/protocol.md)
- [Can I move just the backends?](../placement/protocol.md)
- [Can I see it without an index?](../roundtrip/protocol.md)
- [Why four?](../masks/protocol.md)
