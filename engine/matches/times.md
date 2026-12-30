# What did the choice cost?

I timed blocks of 960 calls on four connections. On Packed, one
reader looked up code 7 each time. The other three looked up code 8.
A block ends with the last reply. I give times in µs per completed
call unless indicated. I rounded after subtracting.

## Live calls on Packed

Stock is unmodified PostgreSQL. Original is the original statement
on the build with the two thresholds. Live is the same build with
the choice enabled. I charge for the choice on every live call.

| Updates | Idle | Matches | Stock | Original | Live | Saved vs stock | Saved vs original |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 473 | Default | 16 | 30.794 | 30.995 | 30.246 | +0.548 | +0.749 |
| 473 | Default | 64 | 30.940 | 30.535 | 31.868 | −0.928 | −1.333 |
| 473 | Default | 112 | 31.302 | 31.053 | 33.345 | −2.042 | −2.292 |
| 473 | Poll | 16 | 8.165 | 8.427 | 6.035 | +2.130 | +2.392 |
| 473 | Poll | 64 | 8.271 | 7.808 | 7.622 | +0.649 | +0.187 |
| 473 | Poll | 112 | 8.234 | 8.133 | 8.514 | −0.279 | −0.380 |
| 715 | Default | 16 | 33.145 | 32.915 | 30.339 | +2.807 | +2.577 |
| 715 | Default | 64 | 32.848 | 32.745 | 32.158 | +0.690 | +0.587 |
| 715 | Default | 112 | 32.916 | 32.963 | 33.232 | −0.316 | −0.269 |
| 715 | Poll | 16 | 9.672 | 9.666 | 5.684 | +3.988 | +3.982 |
| 715 | Poll | 64 | 9.791 | 9.747 | 7.127 | +2.664 | +2.620 |
| 715 | Poll | 112 | 9.815 | 9.838 | 8.487 | +1.328 | +1.351 |

Stock uses another cluster. For the last column I kept the cluster,
connection and allocator fixed. To compare with the allocator change
alone, see `against_pool` in [the estimates](tables/estimates.csv).

## With a recorded answer

I ran a [separate build](../price/protocol.md) which can replay the
path for each of the two keys. Gross is what I saved with the answer
in hand. Choice is the extra time to find the path over replay.
Gross minus Choice gives Net. The live times above already include
the decision.

| Updates | Idle | Matches | Gross | Choice | Net | Control | B − D |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 473 | Default | 16 | +1.954 | +1.227 | +0.726 | −0.069 | −0.097 |
| 473 | Default | 64 | +0.172 | +1.623 | −1.451 | −0.122 | +0.071 |
| 473 | Default | 112 | −0.691 | +1.537 | −2.228 | +0.071 | −0.071 |
| 473 | Poll | 16 | +3.037 | +0.976 | +2.061 | −0.151 | +0.147 |
| 473 | Poll | 64 | +1.563 | +1.370 | +0.193 | +0.118 | +0.139 |
| 473 | Poll | 112 | +0.661 | +1.071 | −0.410 | +0.106 | −0.213 |
| 715 | Default | 16 | +3.762 | +1.138 | +2.624 | −0.054 | −0.122 |
| 715 | Default | 64 | +1.993 | +1.431 | +0.562 | +0.106 | +0.250 |
| 715 | Default | 112 | +0.873 | +1.217 | −0.345 | +0.137 | −0.058 |
| 715 | Poll | 16 | +4.806 | +0.777 | +4.029 | +0.019 | −0.115 |
| 715 | Poll | 64 | +3.038 | +0.831 | +2.207 | −0.230 | +0.144 |
| 715 | Poll | 112 | +2.456 | +0.798 | +1.658 | +0.266 | +0.045 |

Control repeats the subtraction for Choice on the ordinary
two-threshold build. There the third statement also makes the
choice. B and D use the same live statement on that build.

## How much less did I save at 112 than at 16?

For each mix I subtracted the saving at 112 from the saving at 16,
using the original statement on the same connection. On Even, each
reader got 60 of the 240 calls on code 7. With just one key, all four
readers used it. On code 8 the second index stayed closed.

| Updates | Idle | Packed | Even | Only 7 | Only 8 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 473 | Default | +3.041 | +1.071 | +2.832 | +0.001 |
| 473 | Poll | +2.773 | +0.510 | +2.574 | −0.095 |
| 715 | Default | +2.846 | +1.010 | +2.769 | +0.067 |
| 715 | Poll | +2.631 | +0.584 | +2.523 | −0.040 |

## Two speeds

I looked at the [individual boots](pace.csv) after seeing the times
with polling. These are averages on Packed over all six tables,
statements B and D. I chose the split after the run.

| Schedules | Stock | Live | Saved | CPU on 7 | In queue on 7 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 and 2 | 6.583 | 5.485 | +1.097 | 21.909 | 1.068 |
| 3 through 6 | 10.196 | 8.124 | +2.072 | 34.581 | 1.034 |

The first three columns use the block time divided by 960.
The last two use Linux [scheduler counters](../price/price.c)
for the PostgreSQL backend serving code 7 on Stock. I divided
those readings by the 240 calls on that connection. Both units
are µs. CPU time as counted in the guest can differ from time on
a physical processor.

That reader finished last or tied on 2,298 of 2,304 blocks.
I see more time charged to that backend on the slower boots.
I don't know how Windows placed the guest threads.

I [repeated the test](cores/README.md) with one logical processor
per vCPU thread and changed how many cores they shared.

[The question and the prediction](plan.md) · [Results](README.md) ·
[Each schedule](tables/prices.csv) · [Intervals](tables/estimates.csv)
