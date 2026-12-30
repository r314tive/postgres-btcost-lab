# How many entries did the second index return?

I changed how many other rows had the same version as code 7.
The lookup still returned one row. My rule picked the second
index on code 7 every time.

After 473 updates, I saved **0.548 µs** per completed call against
unmodified PostgreSQL at 16 matches. I lost **2.042 µs** at 112.
This was the default idle setting in the Linux guest.

I used four connections and 960 calls per block. On
Packed, one reader looked up code 7 each time. The other three
looked up code 8. I timed each block to the last reply and divided
by 960. The two indexes were already there. Live calls include the
time spent deciding which index to use.

![Time saved on Packed at 16, 64 and 112 entries. Each point averages six schedules.](entries.svg)

## A prediction from earlier tables

I [expected](plan.md) to lose 3 µs of saving, give or take 0.75,
going from 16 to 112 matches. I also expected the saving at 64 to
come within 0.5 µs of the average of the two ends.

| Updates to code 7 | Idle | Drop | 95% interval | Positive | Error at 64 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 473 | Default | 3.041 | 2.687 to 3.374 | 6/6 | −0.562 |
| 473 | Poll | 2.773 | 2.025 to 3.521 | 6/6 | −0.819 |
| 715 | Default | 2.846 | 2.225 to 3.332 | 6/6 | −0.566 |
| 715 | Poll | 2.631 | 1.907 to 3.357 | 6/6 | −0.046 |

The drop came within the range on all four means. The middle point
came close enough on only one. I saved less at 64 than a straight
line between the ends would suggest. On code 8 alone the largest
absolute change between the ends was 0.095 µs.

I compared the original statement with the two thresholds on
the same connection. I averaged B and D over [four rotations](../rotation/protocol.md).
For the intervals I resampled six schedules, keeping the paired
boots together. These are new inputs on two selected update histories.

## What took the time?

I [replayed a recorded choice](../price/protocol.md) on another
build. At 473 updates and the default idle setting, going from 16
to 112 matches cost 2.645 µs even with the answer in hand. The
extra time to choose went up by 0.310 µs.

With polling at 112 matches I saved 0.661 µs with the answer
recorded. It cost 1.071 µs to choose, leaving a loss of 0.410 µs.
At 715 updates and the same count I still saved 1.658 µs.

[Both times, the unmodified server and the controls](times.md) ·
[All the estimates](tables/estimates.csv) · [Predictions](tables/predictions.csv)

## After the last call

On the two-threshold build, a [forced index scan](after.csv)
showed 16 shared buffer accesses at 16 matches and 33 at both
64 and 112. On unmodified PostgreSQL I got 31, 65 and 65. The
preceding calls differed between builds. These counts include
the index and can count a buffer more than once.
I [changed the insert order](layout/README.md) and found 29 heap
pages on one copy and two on the other, at both counts.

I also saw [two speeds on the same guest](times.md#two-speeds)
with polling. I kept all six boots. Then I [chose the host cores](cores/README.md)
for the six QEMU threads and repeated the test.

[Why did 125 matches trip a limit of 128?](limit/README.md)

## Check the result

I used six shared guest CPUs with the [usual idle setting and
polling](../hosts/README.md). Each setting has six timed boots
and one separate control. I checked 576 timed Workbench clusters
and 141,557,760 calls. The control boots are outside those totals.

From this directory with Python 3.10 or later, run

```sh
python3 -B check_matches.py
python3 -B after.py
python3 -B pace.py
python3 -B figure.py
```

[Run on Linux](linux.md) · [Repeat on Ubuntu](ubuntu/README.md) · [Source](probe.py) ·
[Default](default/samples) · [Poll](poll/samples) ·
[Time per schedule](tables/stages.csv)
