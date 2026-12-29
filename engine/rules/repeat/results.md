# Do I need the confidence table?

I compared the fitted rule (kplus) with two fixed thresholds (kfixed).
The primary test was a warmed autocommit call for key 7.

With the same allocator, kfixed took 99.64 µs per call
and kplus took 101.23 µs. The table used 1.60% more time.
The paired 95% interval for the saving was -2.25 to -1.03%.
The predefined rule favours kfixed on this test.

## What changed?

U is the original unique code index. V is the version index.
I measured the time on the client through receipt and checking of the row.
Refusing V after a probe still costs time. Each history has equal weight.

| Build | µs per call | Saving vs PG | Worst vs PG | Losses ≥5% |
| --- | ---: | ---: | ---: | ---: |
| native | 103.00 | — | — | — |
| kpool | 102.44 | +0.54% | s51 (-4.80%) | 0 / 30 |
| kfixed | 99.64 | +3.26% | s13 (-6.76%) | 2 / 30 |
| kplus | 101.23 | +1.71% | s34 (-2.60%) | 0 / 30 |
| klinear | 99.98 | +2.93% | s13 (-3.00%) | 0 / 30 |

Positive savings mean less time. kpool keeps the original plan with
batch reuse. kfixed, kplus and klinear share that storage, the statistics
veto, the four-step limit and the hints. Only two decision functions differ.

| Test vs reference | Saved, µs | Saving | Interval | Worst saving | Losses ≥5% |
| --- | ---: | ---: | ---: | ---: | ---: |
| kfixed vs kpool | +2.801 | +2.73% | +2.17 to +3.18% | s24 (-7.59%) | 2 |
| kplus vs kpool | +1.205 | +1.18% | +0.52 to +1.69% | neighbor (-4.97%) | 0 |
| klinear vs kpool | +2.462 | +2.40% | +1.72 to +2.92% | s24 (-3.17%) | 0 |
| kplus vs kfixed | -1.595 | -1.60% | -2.25 to -1.03% | s32 (-7.53%) | 6 |
| klinear vs kfixed | -0.339 | -0.34% | -0.98 to +0.20% | s22 (-5.42%) | 1 |
| klinear vs kplus | +1.256 | +1.24% | +0.69 to +1.83% | s63 (-2.91%) | 0 |

In each cluster I timed the original plan (A) and the test (B).
I subtracted B from A for each cluster, then took the median
of the six differences per history, then averaged over histories.
The A/A controls gave +0.040 µs on native and -0.101 µs on kpool.
The difference of the within-session savings for kplus and kfixed was
-1.124 µs. Across the three order pairs, the direct
saving ranged from -1.60% to -1.29%.

As a check for shared drift I also gave all 30 histories the same
draw of three order pairs, with replacement. Over all 27 ordered
draws the saving ranged from -1.96% to -1.29%.
These extremes are a sensitivity check, separate from the interval above.

## Did the rules even choose the same index?

These paths come from EXPLAIN after warm-up, before the timed blocks.
I did not log every timed call.

| kfixed → kplus | Histories | kfixed, µs | kplus, µs | Saving |
| --- | ---: | ---: | ---: | ---: |
| U → U | 6 | 105.08 | 104.97 | +0.11% |
| V → U | 16 | 99.15 | 101.78 | -2.65% |
| V → V | 8 | 96.53 | 97.34 | -0.84% |

[All 30 histories](tables/primary.csv) include klinear and the reason
given for each path. A combined path label would indicate that the
observed path changed between rounds.

## Other mixes

The three columns after PostgreSQL compare each rule with storage
reuse alone. The last column compares kplus directly with kfixed.

| Protocol | Key 7 | PG, µs | kfixed | kplus | klinear | kplus vs kfixed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| autocommit | 0% | 85.94 | -0.53% | -1.26% | -1.44% | -0.73% |
| autocommit | 10% | 87.86 | -0.41% | -0.78% | -0.67% | -0.36% |
| autocommit | 50% | 94.52 | +1.43% | +0.30% | +0.57% | -1.15% |
| autocommit | 100% | 103.00 | +2.73% | +1.18% | +2.40% | -1.60% |
| sequential | 0% | 83.15 | -0.74% | -0.77% | -1.35% | -0.03% |
| sequential | 10% | 85.01 | -0.56% | -0.91% | -1.12% | -0.35% |
| sequential | 50% | 92.01 | +1.50% | +0.54% | +0.85% | -0.98% |
| sequential | 100% | 100.40 | +3.46% | +2.00% | +2.86% | -1.51% |
| pipe8 | 0% | 16.04 | -1.64% | -2.23% | -2.51% | -0.58% |
| pipe8 | 10% | 17.64 | +0.55% | -0.69% | -0.21% | -1.25% |
| pipe8 | 50% | 23.95 | +11.59% | +5.29% | +9.26% | -7.13% |
| pipe8 | 100% | 31.59 | +19.93% | +9.37% | +15.39% | -13.18% |
| pipe120 | 0% | 6.55 | -3.70% | -4.10% | -3.58% | -0.38% |
| pipe120 | 10% | 8.16 | +3.87% | +0.53% | +2.07% | -3.48% |
| pipe120 | 50% | 14.29 | +22.11% | +10.21% | +16.97% | -15.28% |
| pipe120 | 100% | 21.98 | +30.60% | +14.59% | +23.52% | -23.06% |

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
| autocommit | 1 | 1355.38 | 1379.32 | 1359.01 | 1373.52 | 1363.77 | -1.07% | -3.01 to -0.13% |
| autocommit | 5 | 382.86 | 374.94 | 373.90 | 376.32 | 372.52 | -0.65% | -1.97 to -0.04% |
| autocommit | 6 | 342.85 | 333.77 | 337.89 | 335.98 | 338.26 | +0.57% | -0.67 to +1.38% |
| autocommit | 16 | 200.76 | 188.92 | 188.47 | 189.37 | 187.88 | -0.48% | -1.54 to -0.05% |
| autocommit | 64 | 128.05 | 122.16 | 120.74 | 121.98 | 121.18 | -1.03% | -1.63 to -0.64% |
| autocommit | 256 | 107.87 | 106.17 | 103.90 | 105.45 | 104.21 | -1.48% | -1.70 to -1.16% |
| pipeline | 1 | 1500.26 | 1507.45 | 1495.24 | 1511.62 | 1501.70 | -1.10% | -1.97 to -0.32% |
| pipeline | 5 | 326.22 | 322.41 | 321.51 | 322.18 | 321.58 | -0.21% | -1.59 to +1.01% |
| pipeline | 6 | 271.44 | 270.81 | 276.86 | 272.61 | 271.94 | +1.54% | +0.86 to +2.98% |
| pipeline | 16 | 118.10 | 113.00 | 112.54 | 113.95 | 113.05 | -1.26% | -1.94 to -0.40% |
| pipeline | 64 | 45.55 | 44.20 | 39.96 | 42.46 | 41.56 | -6.27% | -7.24 to -5.52% |
| pipeline | 256 | 26.87 | 26.30 | 21.53 | 24.32 | 23.30 | -12.99% | -13.74 to -12.19% |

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
| autocommit | kpool vs native | 0.000 | +0.557 | +55.7 |
| autocommit | kfixed vs native | 0.000 | +3.358 | +335.8 |
| autocommit | kplus vs native | 357.118 | +1.762 | -180.9 |
| autocommit | klinear vs native | 357.164 | +3.019 | -55.3 |
| autocommit | kplus vs kfixed | 357.118 | -1.595 | -516.6 |
| autocommit | klinear vs kfixed | 357.164 | -0.339 | -391.1 |
| pipe120 | kplus vs kfixed | 357.118 | -3.451 | -702.2 |
| pipe120 | klinear vs kfixed | 357.164 | -1.527 | -509.8 |
| pipe8 | kplus vs kfixed | 357.118 | -3.293 | -686.4 |
| pipe8 | klinear vs kfixed | 357.164 | -1.414 | -498.5 |
| sequential | kplus vs kfixed | 357.118 | -1.458 | -502.9 |
| sequential | klinear vs kfixed | 357.164 | -0.600 | -417.1 |

At the autocommit point estimate, kplus would need
202.6 million key 7 calls to repay training against native.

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
| autocommit | 10% | -1.54% | -0.36% | +0.26% |
| autocommit | 50% | -2.73% | -1.15% | +0.46% |
| pipe120 | 10% | -14.02% | -3.48% | +1.00% |
| pipe120 | 50% | -33.99% | -15.28% | -0.91% |
| pipe8 | 10% | -6.16% | -1.25% | +0.54% |
| pipe8 | 50% | -16.64% | -7.13% | -0.30% |
| sequential | 10% | -1.24% | -0.35% | +0.64% |
| sequential | 50% | -2.55% | -0.98% | +0.64% |

The [assignments](tables/sensitivity.csv) use the measured medians
without interpolation. [Regret](tables/regret.csv) charges training
once and compares one build for the entire mix against the best single
build in hindsight. These calculations hold the timings fixed.

I also asked which build minimises the worst extra time for 100 million
autocommit calls. Each local share must be 0%, 10%, 50% or 100%.

| Overall share | Build | Largest loss, s | Against |
| --- | --- | ---: | --- |
| 0% | kpool | 0.0 | kpool |
| 10% | kpool | 107.1 | kfixed |
| 50% | kfixed | 124.1 | kpool |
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
