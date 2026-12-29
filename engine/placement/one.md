# One block

I took the first cluster in the first timed run, `t1/0000`.
This is the first block on statement B with the even mix in Half.
I used [unmodified PostgreSQL](../scaling/host.md). Each reader made
60 calls on key 7 and 180 on key 8. The four clients ran on four
guest CPUs. None of the eight processes changed CPUs in this block.

![Four client loops with the PostgreSQL backends of C and D exchanged](one.svg)

The client on CPU 1 finished 4.014 ms after release. The one on CPU 4
finished at 14.679 ms. The parent had to wait for both.

| Elapsed time since release | ms |
| --- | ---: |
| Mean start | 0.082325 |
| Mean time in the loop | 9.360475 |
| Last finish minus mean finish | 5.235900 |
| Collect the last reply | 0.035200 |
| Total | 14.713900 |

I divided the total by **960** to get 15.327 µs per completed call.
For the time inside one reader's loop, I'd subtract that reader's
start from its finish and divide by **240**.

I used [one.py](one.py) to read the clocks from the [archive](runs.tar.gz).
Run it from this directory. The figure shows one block. The
[comparison](README.md) includes all six runs.

```sh
python3 -B one.py
```
