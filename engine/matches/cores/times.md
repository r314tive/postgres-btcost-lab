# Times on three and six cores

I ran [four settings](plan.md) in each of six schedules. D is the
default idle setting in the Linux guest. P is `idle=poll`. The number
is how many host cores I allowed the six vCPU threads to use.

## Four readers

I used four connections and 960 calls per block. I divided the
time to the last reply by 960. Times and savings below are in µs
per completed call. I subtracted before rounding.

- Stock is unmodified PostgreSQL.
- Original and Live are the original statement and the two
  thresholds on the same connection. Live includes the cost of
  trying a path and keeping or discarding it.
- Pool has just the change to how the scan reuses memory.

For each of the three savings I subtracted Live. Stock and Pool
each ran on a separate cluster. I averaged B and D over the [four
rotations](../../rotation/protocol.md), then over both cluster orders
and the six tables. The tables combine 473 or 715 updates with 16,
64 or 112 matches in the second index.

### Packed

One connection got all 240 calls on code 7. The others got code 8.

| | Stock | Original | Live | vs stock | vs pool | vs original | Control | B − D |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| D6 | 27.512 | 27.498 | 27.548 | −0.036 | +0.012 | −0.051 | +0.018 | −0.039 |
| D3 | 31.291 | 31.282 | 31.159 | +0.131 | +0.167 | +0.123 | −0.013 | −0.045 |
| P6 | 6.030 | 6.018 | 4.777 | +1.253 | +1.222 | +1.241 | −0.136 | +0.017 |
| P3 | 11.474 | 11.412 | 9.159 | +2.315 | +2.139 | +2.253 | +0.047 | −0.044 |

### Even

Each connection got 60 calls on code 7 and 180 on code 8.

| | Stock | Original | Live | vs stock | vs pool | vs original | Control | B − D |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| D6 | 25.965 | 25.817 | 26.008 | −0.043 | −0.137 | −0.190 | −0.051 | −0.049 |
| D3 | 28.856 | 28.819 | 28.950 | −0.094 | −0.089 | −0.131 | +0.044 | +0.106 |
| P6 | 4.069 | 4.061 | 3.717 | +0.352 | +0.286 | +0.344 | −0.009 | −0.005 |
| P3 | 5.765 | 5.785 | 5.441 | +0.324 | +0.252 | +0.344 | −0.023 | +0.097 |

## How much did I pay to choose?

I ran a [separate build](../../price/protocol.md) on the same
inputs. It checks each choice against the recorded path. A uses
the original plan. B and D make the choice. C replays it.

On Packed, Gross is A minus C. Choice is the average of B and D
minus C. Subtracting Choice from Gross gives Net on this build.
The savings above already include the decision.

| | Gross | Choice | Net | Control | Choice − control | B − D |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| D6 | +0.660 | +0.747 | −0.087 | +0.018 | +0.729 | −0.039 |
| D3 | +1.601 | +1.371 | +0.230 | −0.013 | +1.384 | −0.045 |
| P6 | +1.791 | +0.506 | +1.285 | −0.136 | +0.642 | +0.017 |
| P3 | +3.670 | +1.417 | +2.253 | +0.047 | +1.370 | −0.044 |

Control repeats the Choice calculation on the ordinary build,
where C also makes the choice. B − D compares the same live
statement with itself there. I kept both checks in the tables.

## Which connection finished last?

On Packed I recorded the finish of each reader relative to the
start of the block. Mean is the average of the four finishes divided
by 960. Gap is the time left until the end of the block, also divided
by 960. Their sum gives Stock or Live above.

| | Build | Mean | Gap | CPU 7 | Queue 7 | CPU 8 | End 7 | Last 7, % |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| D6 | Stock | 24.449 | 3.063 | 60.853 | 4.124 | 46.188 | 108.722 | 92.0 |
| D6 | Live | 24.603 | 2.946 | 60.564 | 4.217 | 46.830 | 108.569 | 91.9 |
| D3 | Stock | 27.422 | 3.869 | 72.270 | 4.809 | 51.609 | 124.582 | 98.0 |
| D3 | Live | 27.549 | 3.611 | 70.768 | 4.909 | 52.240 | 123.640 | 97.0 |
| P6 | Stock | 3.528 | 2.502 | 20.775 | 0.941 | 7.252 | 24.094 | 100.0 |
| P6 | Live | 3.249 | 1.528 | 15.621 | 1.050 | 7.397 | 19.050 | 98.5 |
| P3 | Stock | 5.732 | 5.743 | 39.110 | 1.024 | 10.506 | 45.867 | 99.9 |
| P3 | Live | 5.228 | 3.931 | 30.275 | 1.172 | 10.773 | 36.543 | 98.5 |

For the three [scheduler readings](../../price/price.c) I used
240 calls per backend. CPU 7 and Queue 7 are time on CPU and time
in the run queue for the backend serving code 7. CPU 8 averages
the other three. End 7 is that reader's finish time divided by
240. Last 7 counts ties in 2,304 blocks per row. Linux accounted
for time inside the guest. I didn't measure physical CPU time
for those backends.

## Three minus six

I subtracted Six from Three within each schedule on Packed.
For percentages I used `100 × (Three / Six − 1)` for each pair
of times. P − D compares those two changes in the same schedule.
The difference of percentages is in percentage points (pp).

| Schedule | Stock D, % | Stock P, % | P − D, pp | Saving D, µs | Saving P, µs |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | +14.1 | +89.2 | +75.2 | +0.268 | +0.924 |
| 2 | +13.0 | +90.0 | +77.1 | +0.426 | +1.062 |
| 3 | +15.6 | +92.9 | +77.3 | +0.299 | +1.325 |
| 4 | +13.9 | +91.7 | +77.7 | +0.036 | +1.131 |
| 5 | +12.8 | +90.7 | +77.9 | −0.605 | +1.105 |
| 6 | +13.1 | +87.2 | +74.1 | +0.582 | +0.828 |

Saving uses Stock as the reference. Same connection uses Original.
The intervals use all 46,656 ways of drawing six whole schedules
with replacement. Positive counts the schedules above zero.

| Measure | Idle | Unit | Change | 95% interval | Positive |
| --- | --- | --- | ---: | ---: | ---: |
| Stock | D | % | +13.7 | +13.1 to +14.6 | 6/6 |
| Stock | P | % | +90.3 | +88.8 to +91.7 | 6/6 |
| Stock | P − D | pp | +76.6 | +75.4 to +77.6 | 6/6 |
| Live | D | % | +13.1 | +11.8 to +14.4 | 6/6 |
| Live | P | % | +91.7 | +90.7 to +93.0 | 6/6 |
| Live | P − D | pp | +78.6 | +76.6 to +80.6 | 6/6 |
| Stock | D | µs | +3.779 | +3.611 to +3.990 | 6/6 |
| Stock | P | µs | +5.445 | +5.351 to +5.526 | 6/6 |
| Stock | P − D | µs | +1.666 | +1.504 to +1.832 | 6/6 |
| Live | D | µs | +3.611 | +3.284 to +3.924 | 6/6 |
| Live | P | µs | +4.382 | +4.327 to +4.428 | 6/6 |
| Live | P − D | µs | +0.771 | +0.438 to +1.111 | 6/6 |
| Saving | D | µs | +0.168 | −0.168 to +0.430 | 5/6 |
| Saving | P | µs | +1.063 | +0.938 to +1.187 | 6/6 |
| Saving | P − D | µs | +0.895 | +0.555 to +1.277 | 6/6 |
| Same connection | D | µs | +0.173 | −0.036 to +0.371 | 4/6 |
| Same connection | P | µs | +1.012 | +0.908 to +1.116 | 6/6 |
| Same connection | P − D | µs | +0.838 | +0.616 to +1.048 | 6/6 |
| Choice | D | µs | +0.624 | +0.546 to +0.710 | 6/6 |
| Choice | P | µs | +0.911 | +0.822 to +0.997 | 6/6 |
| Choice | P − D | µs | +0.287 | +0.194 to +0.388 | 6/6 |

## Savings in percent

After the run I calculated `100 × (Stock − Live) / Stock` on each
boot. These are averages of those percentages. The last three
columns compare Three with Six in percentage points.

| Mix | Idle | Six, % | Three, % | Change | 95% interval | Positive |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Packed | D | −0.13 | +0.42 | +0.55 | −0.62 to +1.44 | 5/6 |
| Packed | P | +20.78 | +20.17 | −0.61 | −1.61 to +0.39 | 2/6 |
| Even | D | −0.17 | −0.33 | −0.16 | −0.62 to +0.37 | 2/6 |
| Even | P | +8.65 | +5.62 | −3.03 | −4.31 to −1.58 | 0/6 |

[Each percentage](tables/share.csv) uses all six tables on that
boot. The earlier percentage comparison asked how much longer
the same work took when I used three cores.

## Host time

These are [Windows counters](../../hosts/reading.md#what-windows-saw)
and driver times, averaged over the six timed boots in each row.
Idle is QEMU CPU seconds per second with no clients. Driver is
elapsed seconds for the workload, including all four builds, setup
and checks. QEMU is its process CPU time during the driver. The
last column counts just the six vCPU threads in the same interval.
I used these readings to check what the guest cost to run.

| | Idle | Driver, s | QEMU, CPU s | vCPU threads, CPU s |
| --- | ---: | ---: | ---: | ---: |
| D6 | 0.019 | 372.8 | 1159.4 | 1146.8 |
| D3 | 0.007 | 414.4 | 1279.8 | 1266.6 |
| P6 | 6.002 | 105.5 | 632.6 | 630.0 |
| P3 | 6.000 | 155.0 | 929.0 | 925.4 |

[Results](README.md) · [Timings by table](tables/prices.csv) ·
[Finishes](tables/pace.csv) · [Six observations and intervals](tables/estimates.csv) ·
[Driver time and CPU use](tables/stages.csv)
