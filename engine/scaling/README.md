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

## Next run

I fixed the SQL and order before timing. Each block contains 960 calls.
I vary the number of readers from one to twelve. I also change CPU
placement at four readers, try longer blocks and measure new connections.

[Inputs](inputs.json) · [Schedule](study.py) · [Run it again](replay.md)

```sh
python3 -B previous.py --verify
python3 -B study.py
```
