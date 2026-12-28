# Do I need the confidence table?

I compared the fitted rule (kplus) with two fixed thresholds (kfixed).
The primary test was a warmed autocommit call for key 7.

With the same allocator, kfixed took 104.56 µs per call
and kplus took 105.63 µs. The table used 1.02% more time.
The paired 95% interval for the saving was -1.60 to -0.17%.
The predefined rule favours kfixed on this test.

## What changed?

U is the original unique code index. V is the version index.
I measured the time on the client through receipt and checking of the row.
Refusing V after a probe still costs time. Each history has equal weight.

| Build | µs per call | Saving vs PG | Worst vs PG | Losses ≥5% |
| --- | ---: | ---: | ---: | ---: |
| native | 108.23 | — | — | — |
| kpool | 107.65 | +0.53% | s62 (-4.79%) | 0 / 30 |
| kfixed | 104.56 | +3.39% | s24 (-6.01%) | 1 / 30 |
| kplus | 105.63 | +2.40% | s53 (-3.62%) | 0 / 30 |
| klinear | 104.88 | +3.09% | sparse (-6.27%) | 1 / 30 |

Positive savings mean less time. kpool keeps the original plan with
batch reuse. kfixed, kplus and klinear share that storage, the statistics
veto, the four-step limit and the hints. Only two decision functions differ.

| Test vs reference | Saved, µs | Saving | Interval | Worst saving | Losses ≥5% |
| --- | ---: | ---: | ---: | ---: | ---: |
| kfixed vs kpool | +3.087 | +2.87% | +2.13 to +3.59% | s24 (-5.73%) | 1 |
| kplus vs kpool | +2.019 | +1.88% | +1.26 to +2.73% | s53 (-4.56%) | 0 |
| klinear vs kpool | +2.768 | +2.57% | +1.88 to +3.22% | common (-4.42%) | 0 |
| kplus vs kfixed | -1.068 | -1.02% | -1.60 to -0.17% | s43 (-8.25%) | 4 |
| klinear vs kfixed | -0.320 | -0.31% | -1.09 to +0.49% | s22 (-8.39%) | 2 |
| klinear vs kplus | +0.749 | +0.71% | -0.15 to +1.28% | common (-5.02%) | 1 |

In each cluster I timed the original plan (A) and the test (B).
I subtracted B from A for each cluster, then took the median
of the six differences per history, then averaged over histories.
The A/A controls gave +0.082 µs on native and -0.087 µs on kpool.
The difference of the within-session savings for kplus and kfixed was
-1.214 µs. Across the three order pairs, the direct
saving ranged from -1.46% to +0.03%.

As a check for shared drift I also gave all 30 histories the same
draw of three order pairs, with replacement. Over all 27 ordered
draws the saving ranged from -1.46% to +0.03%.
These extremes are a sensitivity check, separate from the interval above.

## Did the rules even choose the same index?

These paths come from EXPLAIN after warm-up, before the timed blocks.
I did not log every timed call.

| kfixed → kplus | Histories | kfixed, µs | kplus, µs | Saving |
| --- | ---: | ---: | ---: | ---: |
| U → U | 6 | 109.19 | 108.99 | +0.18% |
| V → U | 16 | 104.15 | 106.15 | -1.92% |
| V → V | 8 | 101.93 | 102.07 | -0.14% |

[All 30 histories](tables/primary.csv) include klinear and the reason
given for each path. A combined path label would indicate that the
observed path changed between rounds.

## Other mixes

The three columns after PostgreSQL compare each rule with storage
reuse alone. The last column compares kplus directly with kfixed.

| Protocol | Key 7 | PG, µs | kfixed | kplus | klinear | kplus vs kfixed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| autocommit | 0% | 89.87 | -0.71% | -1.07% | -1.75% | -0.35% |
| autocommit | 10% | 91.65 | +0.01% | +0.61% | -0.27% | +0.60% |
| autocommit | 50% | 99.34 | +1.56% | +0.97% | +1.13% | -0.61% |
| autocommit | 100% | 108.23 | +2.87% | +1.88% | +2.57% | -1.02% |
| sequential | 0% | 87.04 | -0.74% | -1.04% | -1.80% | -0.30% |
| sequential | 10% | 88.87 | +0.07% | +0.65% | -0.24% | +0.57% |
| sequential | 50% | 96.59 | +1.40% | +1.08% | +1.12% | -0.32% |
| sequential | 100% | 105.73 | +3.15% | +1.74% | +2.72% | -1.45% |
| pipe8 | 0% | 16.89 | -1.76% | -2.11% | -2.90% | -0.35% |
| pipe8 | 10% | 18.45 | +0.37% | +0.37% | +0.19% | -0.002% |
| pipe8 | 50% | 25.19 | +11.85% | +5.97% | +8.67% | -6.66% |
| pipe8 | 100% | 33.45 | +19.71% | +9.82% | +15.33% | -12.31% |
| pipe120 | 0% | 6.81 | -3.67% | -4.08% | -3.92% | -0.40% |
| pipe120 | 10% | 8.53 | +6.43% | +2.96% | +4.06% | -3.70% |
| pipe120 | 50% | 14.98 | +21.66% | +10.93% | +16.90% | -13.70% |
| pipe120 | 100% | 23.36 | +30.55% | +15.45% | +23.38% | -21.74% |

Except in autocommit, one transaction contains 120 calls. The timer
includes BEGIN and COMMIT. Pipeline figures divide elapsed block time by 120.
They describe throughput. A particular reply may take longer.

## A new connection

I timed connection, preparation, calls with row checks and deallocation
on ten histories. Each entry is µs per call on key 7. The interval
compares kplus with kfixed. Key 8 and all contrasts are in
[short-diff.csv](tables/short-diff.csv).

| Protocol | Calls | PG | kpool | kfixed | kplus | klinear | Saving | Interval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| autocommit | 1 | 1523.68 | 1529.24 | 1536.40 | 1500.88 | 1531.22 | +2.31% | +0.45 to +5.65% |
| autocommit | 5 | 425.72 | 419.43 | 409.77 | 405.70 | 416.22 | +0.99% | -0.74 to +3.53% |
| autocommit | 6 | 387.65 | 369.97 | 377.22 | 372.26 | 378.75 | +1.31% | -0.21 to +2.60% |
| autocommit | 16 | 223.32 | 205.88 | 210.08 | 207.20 | 208.77 | +1.37% | -0.37 to +2.05% |
| autocommit | 64 | 140.48 | 134.40 | 133.19 | 132.76 | 133.39 | +0.33% | -0.94 to +1.20% |
| autocommit | 256 | 117.08 | 114.18 | 113.92 | 113.41 | 113.74 | +0.45% | -0.66 to +1.18% |
| pipeline | 1 | 1677.64 | 1675.48 | 1693.17 | 1649.64 | 1691.45 | +2.57% | +0.28 to +4.44% |
| pipeline | 5 | 365.33 | 367.37 | 362.69 | 356.54 | 364.88 | +1.69% | +0.17 to +4.38% |
| pipeline | 6 | 306.59 | 303.83 | 312.30 | 300.32 | 305.66 | +3.84% | +1.59 to +4.86% |
| pipeline | 16 | 131.97 | 128.56 | 128.60 | 126.52 | 130.43 | +1.62% | -0.47 to +2.46% |
| pipeline | 64 | 51.72 | 50.51 | 45.88 | 47.49 | 47.71 | -3.49% | -5.38 to -1.93% |
| pipeline | 256 | 29.99 | 29.39 | 24.22 | 27.33 | 25.91 | -12.85% | -14.08 to -11.77% |

The first five calls, or the whole run if shorter, used custom
plans. Later calls used generic plans. A difference on the first five
calls cannot come from switching indexes in a generic plan.
I excluded the plan counters and closing the connection from the timer.
In the warmed tests the largest
retained allocation after DEALLOCATE ALL was 98,656 bytes per backend.

## Does the fitted rule repay training?

I charged for the earlier Workbench training interval and the measured
fit once, plus calibration for klinear. kfixed requires no fitting.
This prices the measured training procedure. It excludes development,
choosing the thresholds, compilation, maintenance and future refits.

| Key 7 only | Test vs reference | Setup, s | Saved, µs | Net after 100M calls, s |
| --- | --- | ---: | ---: | ---: |
| autocommit | kpool vs native | 0.000 | +0.577 | +57.7 |
| autocommit | kfixed vs native | 0.000 | +3.664 | +366.4 |
| autocommit | kplus vs native | 357.118 | +2.596 | -97.6 |
| autocommit | klinear vs native | 357.164 | +3.344 | -22.7 |
| autocommit | kplus vs kfixed | 357.118 | -1.068 | -464.0 |
| autocommit | klinear vs kfixed | 357.164 | -0.320 | -389.1 |
| pipe120 | kplus vs kfixed | 357.118 | -3.412 | -698.3 |
| pipe120 | klinear vs kfixed | 357.164 | -1.620 | -519.2 |
| pipe8 | kplus vs kfixed | 357.118 | -3.238 | -680.9 |
| pipe8 | klinear vs kfixed | 357.164 | -1.434 | -500.6 |
| sequential | kplus vs kfixed | 357.118 | -1.470 | -504.1 |
| sequential | klinear vs kfixed | 357.164 | -0.448 | -402.0 |

At the autocommit point estimate, kplus would need
137.6 million key 7 calls to repay training against native.

Net time equals millions of calls times µs saved, less the one-time
cost in seconds. [Payback](tables/payback.csv) divides by positive point
estimates only. If the interval covers zero a finite estimate is unreliable.

## How much does placement matter?

This last check is exploratory. Keep the 30 histories equally busy and
the overall share of key 7 fixed. Allow each history to use any one of
the four measured shares. These are possible extrema of kplus savings
against kfixed before charging for fitting.

| Protocol | Key 7 | Worst | Equal shares | Best |
| --- | ---: | ---: | ---: | ---: |
| autocommit | 10% | -1.49% | +0.60% | +1.34% |
| autocommit | 50% | -2.44% | -0.61% | +1.40% |
| pipe120 | 10% | -14.21% | -3.70% | +1.62% |
| pipe120 | 50% | -33.76% | -13.70% | +0.11% |
| pipe8 | 10% | -6.14% | -0.002% | +1.58% |
| pipe8 | 50% | -15.95% | -6.66% | +0.63% |
| sequential | 10% | -1.70% | +0.57% | +1.50% |
| sequential | 50% | -2.74% | -0.32% | +1.67% |

The [assignments](tables/sensitivity.csv) use the measured medians
without interpolation. [Regret](tables/regret.csv) charges training
once and compares one build for the entire mix against the best single
build in hindsight. These calculations hold the timings fixed.

I also asked which build minimises the worst extra time for 100 million
autocommit calls. Each local share must be 0%, 10%, 50% or 100%.

| Overall share | Build | Largest loss, s | Against |
| --- | --- | ---: | --- |
| 0% | kpool | 0.0 | kpool |
| 10% | kfixed | 149.9 | native |
| 50% | kfixed | 138.9 | kpool |
| 100% | kfixed | 0.0 | kfixed |

## Scope

48 functional checks, 900 warmed runs and 200 connection tests each
used a new cluster. The client timed 13,824,000 warmed calls and
1,113,600 calls on 19,200 fresh connections. Calls in a block are
dependent. The intervals resample complete order pairs within each
history 2,500 times with the builds kept together. The histories are
fixed and were chosen to distinguish these rules. Their frequencies
on other systems are unknown.

[All timings](tables/) · [SQL and Workbench records](runs.tar.gz)
