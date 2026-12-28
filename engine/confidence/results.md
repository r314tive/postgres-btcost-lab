# When does it pay to open the other index?

On 12 synthetic histories, warmed plans and only key 7, selection with batch reuse saved +7.1% in autocommit and +34.9% per call in a pipeline of 120. Autocommit waits for one row at a time. The pipeline figure divides a block including BEGIN and COMMIT by 120.

I measured the whole rule including the statistics veto, score, continuation check, work cap and temporary hints. A separate change reuses free space for B-tree batches.

| Mode | Key 7 | Selection vs PG | Storage vs PG | Both vs PG | Selection with storage fixed | Interval for last column |
|---|---:|---:|---:|---:|---:|---:|
| Autocommit | 0% | -0.6% | +0.4% | -0.5% | -0.9% | -1.7% … +0.0% |
| Autocommit | 10% | -0.7% | +0.8% | +0.4% | -0.4% | -1.3% … +0.5% |
| Autocommit | 50% | -2.3% | +1.0% | +3.9% | +3.0% | +2.1% … +4.1% |
| Autocommit | 100% | -4.7% | +1.6% | +7.1% | +5.6% | +4.1% … +6.7% |
| Pipeline of 120 | 0% | -4.0% | +1.8% | -0.8% | -2.7% | -6.2% … -0.9% |
| Pipeline of 120 | 10% | +2.3% | +2.8% | +9.0% | +6.3% | +3.6% … +8.8% |
| Pipeline of 120 | 50% | +15.8% | +2.2% | +26.4% | +24.8% | +21.9% … +28.2% |
| Pipeline of 120 | 100% | +19.4% | +2.9% | +34.9% | +33.0% | +29.7% … +35.2% |

Holding storage fixed shows the added saving from selection after paying for it. The percentages do not add. The intervals resample rounds on these histories. Other data and allocators may give different results.

In a 24-history server loop the worst slowdowns against PostgreSQL were 6.5% for the confidence table, 44.6% for simple thresholds and 20.3% for the time estimate. I found no clear average advantage over the thresholds. This client series lacked the simple rule with reuse. I [tested that separately](../rules/README.md).

On key 7 in autocommit, selection added 5.78 µs with ordinary allocation and saved 6.85 µs with reuse. The saving held in both orders. It averaged 16.41 µs on six histories that switched and cost 2.71 µs on the other six. At a 10% share of key 7 the autocommit gain was unclear.

I would test long runs where U is expensive first. One training run and fitting the rule cost about 52 million warmed key 7 calls in autocommit or 35 million in a pipeline at the measured saving with storage fixed. The backend keeps up to two free blocks, roughly 96 KiB with contexts. It keeps no rows or TIDs.

With storage fixed, 64 calls was the first tested lifetime with positive intervals for both modes. Including connection, savings were 2.56% in autocommit and 14.16% in a pipeline. The intervals crossed zero at 16. I did not test between those points.

**New session, autocommit.** On eight repeated cases, 256 calls for key 7 including preparation, results and DEALLOCATE ALL saved +5.0% against PostgreSQL. Including connection the saving was +4.8% with interval +3.9% … +7.6%. With storage fixed and connection included, selection saved +3.6% with interval +2.4% … +6.0%.

**New session, pipeline.** On eight repeated cases, 256 calls for key 7 including preparation, results and DEALLOCATE ALL saved +27.6% against PostgreSQL. Including connection the saving was +23.8% with interval +19.6% … +29.7%. With storage fixed and connection included, selection saved +22.9% with interval +18.1% … +29.1%.

On the 16 validation histories the confidence threshold alone failed to pay for the second probe. An early statistics veto saved 7.0% on key 7. Frequencies alone saved more on average but their worst slowdown was 95.6% against 27.0% with the early veto. Keeping the original path still cost time on the control key.

Times are in microseconds. Positive savings mean less time than the stated baseline. PG is unmodified PostgreSQL. Wins and losses count histories. Stage names match the archive.

## What changes the answer?

U is the original unique code index. V is a B-tree on (tenant, ver). Key 7 is the main lookup and 8 the control. Some histories update another key. I keep the series separate.

On six repeated histories with the same path choices, the cautious rule saved +19.1% in SPI and -4.1% on a synchronous autocommit client. None of the three SPI wins above 5% kept that margin in autocommit. I then changed batch storage separately.

On ten kwire histories with auto planning and autocommit, the continuation check with transaction-local reuse took 114.05 µs against 109.16 µs for PostgreSQL on key 7. Savings were -4.5% between builds and -4.4% within one process. The server gain did not carry over to individual synchronous calls here.

Across six selected kdiff cases the decision added 2.64 µs per synchronous call. A pipeline of 256 with one Sync saved 6.00 µs per call. The SPI loop saved 5.68 µs. All three include server instrumentation.

With one match, V can still visit dozens of leaves looking for a second batch. On 12 deliberately difficult klimit histories the server loop took 27.87 µs on PG, 61.03 µs without a limit and 23.63 µs with four steps. The cap leaves some losses and gives no upper bound on latency.

In kperf I separated batch allocation from selection on 12 histories. The client timer includes sending parameters and checking results. In-server timers are off. Pipeline time is per call over the whole block.

| Client | Key 7 | PG | Selection | Storage | Both | Both vs PG | Selection with storage fixed |
|---|---:|---:|---:|---:|---:|---:|---:|
| Autocommit | 10% | 100.42 | 101.15 | 99.59 | 99.97 | +0.4% | -0.4% |
| Autocommit | 100% | 123.44 | 129.22 | 121.49 | 114.65 | +7.1% | +5.6% |
| Pipeline of 120 | 10% | 10.40 | 10.16 | 10.11 | 9.47 | +9.0% | +6.3% |
| Pipeline of 120 | 100% | 31.48 | 25.37 | 30.58 | 20.49 | +34.9% | +33.0% |

The plans above were warm. Section 9 covers paired tests, phases, different mixes and fresh connections. Section 11 charges for training. I would keep the prototype disabled by default.

## 1. How I chose a path

The query asks for `code = $1 AND ver = $2`. I keep the child that PostgreSQL chose on the unique U(code) index. V(tenant, ver) is another plain index scan. I only wrap plans that already chose U. The first test forces a generic plan with `application_name = btprobe`. The libpq tests also allow automatic planning.

I trained on 81 histories, two builds and two orders, 324 runs in all. A win required a saving above 5% after both probes. Each cell gives wins and the Wilson lower bound. Nine wins out of nine give 70.08%. Three cells met the 60% threshold set before validation.

| First U batch, TIDs | V 1–16 | V 17–128 | V ≥ 129 |
|---|---:|---:|---:|
| 384–639 | 4/9 · 18.87% | 1/9 · 1.98% | 0/9 · 0.00% |
| 640–895 | **9/9 · 70.08%** | 4/9 · 18.87% | 0/9 · 0.00% |
| 896 or more | **9/9 · 70.08%** | **9/9 · 70.08%** | 2/9 · 6.32% |

No cell below 640 U TIDs passes. I skip V there. A failed V probe leaves the first U batch ready, with the second descent already paid. The early veto also skips the wrapper if statistics cannot establish one distinct tenant. A frequent ver estimated above 128 rows rules out V.

The two training rounds disagreed on 1 of 81 labels. For U ≥ 896 and V from 17 to 128, one round had 9 wins and the other 8. This moves the lower bound from 70.08% to 56.50%, across the cutoff. The frozen table uses the mean over both rounds. The score is specific to the grid.

## 2. Validation on new histories, kvalid

| Build | Prepared, 7 | Saving | Prepared, 8 | New plan, 7 | Saving | Wins / losses ≥5% on 7 |
|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | 20.57 | — | 3.99 | 37.55 | — | — |
| Frequencies | 18.50 | +10.1% | 4.32 | 38.24 | -1.8% | 7 / 4 |
| U wrapper | 21.01 | -2.1% | 4.39 | 39.86 | -6.2% | 0 / 3 |
| Confidence | 20.61 | -0.2% | 4.38 | 41.72 | -11.1% | 4 / 7 |
| Early veto | 19.12 | +7.0% | 4.35 | 38.15 | -1.6% | 4 / 5 |

With the early veto, key 7 saved 1.449 µs and the shorter key 8 lost 0.358 µs. An even split saved 0.545 µs per query. With equal weight per history, the break-even share was 19.8% for key 7.

| History | PostgreSQL | Frequencies | U wrapper | Confidence | Early veto |
|---|---:|---:|---:|---:|---:|
| both | 29.63 | 30.20 | 30.31 | 36.10 | 30.10 |
| hidden | 28.10 | 17.00 | 30.62 | 19.50 | 19.14 |
| long | 29.16 | 11.34 | 28.47 | 13.99 | 13.80 |
| longfew | 26.01 | 12.09 | 26.80 | 14.99 | 16.52 |
| medium | 19.09 | 19.77 | 18.97 | 25.67 | 20.06 |
| middle | 16.08 | 11.91 | 16.44 | 16.46 | 16.36 |
| near | 17.10 | 11.22 | 17.33 | 17.75 | 17.40 |
| neighbor | 3.85 | 4.22 | 5.05 | 4.61 | 4.21 |
| popular | 26.47 | 27.24 | 27.06 | 33.87 | 27.00 |
| rare | 22.10 | 11.66 | 21.99 | 14.80 | 15.20 |
| refresh | 26.92 | 26.84 | 27.05 | 33.90 | 27.04 |
| short | 12.80 | 11.80 | 14.06 | 13.23 | 14.39 |
| small | 7.32 | 9.84 | 7.47 | 7.58 | 7.46 |
| stale | 28.04 | 40.46 | 27.84 | 34.38 | 34.69 |
| uptick | 14.55 | 28.46 | 14.82 | 14.67 | 14.78 |
| warm | 21.87 | 21.92 | 21.85 | 28.31 | 27.78 |

**Confidence.** Resampling paired rounds within each history gave a descriptive interval for savings on key 7 from -4.4% to +1.8%. The histories stay fixed.

**Early veto.** Resampling paired rounds within each history gave a descriptive interval for savings on key 7 from +3.5% to +8.7%. The histories stay fixed.

## 3. A change in the distribution, kstress

| Build | Prepared, 7 | Saving | Prepared, 8 | New plan, 7 | Saving | Wins / losses ≥5% on 7 |
|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | 34.82 | — | 4.03 | 54.21 | — | — |
| Frequencies | 36.14 | -3.8% | 4.25 | 56.98 | -5.1% | 5 / 3 |
| Confidence | 40.30 | -15.8% | 4.26 | 62.33 | -15.0% | 3 / 4 |
| Early veto | 29.57 | +15.1% | 3.99 | 47.55 | +12.3% | 3 / 1 |

| History | PostgreSQL | Frequencies | Confidence | Early veto |
|---|---:|---:|---:|---:|
| skew16 | 28.17 | 55.19 | 59.43 | 27.74 |
| skew4 | 29.34 | 42.62 | 45.38 | 27.48 |
| skew64 | 27.67 | 79.83 | 83.69 | 27.74 |
| skip16 | 28.10 | 16.23 | 19.87 | 28.09 |
| skip4 | 30.08 | 12.04 | 15.31 | 27.74 |
| skip64 | 28.16 | 26.02 | 28.45 | 27.85 |
| wide | 53.81 | 11.14 | 14.09 | 13.41 |
| widepop | 53.20 | 46.01 | 56.20 | 56.52 |

In skew64 the first V batch had 10 TIDs out of 506 candidates. Switching raised the time from 27.67 to 83.69 µs. The early veto took 27.74 µs. On skip4 the same veto missed a useful switch. Some inputs were outside the training range.

### What did the rule miss?

I repeated the SQL on fresh clusters in kcounter. V saved more than 5% on 4 of 4 allowed switches and on 4 of 11 measured refusals. One case with a single U TID is outside the comparison. Always trying V after several U TIDs added 7.6% on key 7.

## 4. Repeated calls, kfollow

I tried 14 more histories. After an expensive V, kmemory skips up to 31 matching attempts for that index OID and ver. In one transaction klease also reuses a positive decision up to seven times for the same indexes, parameters and snapshot fields. Each call reads and checks the row again.

| Build | Prepared, 7 | Saving | Prepared, 8 | New plan, 7 | Saving | Wins / losses ≥5% on 7 |
|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | 24.53 | — | 3.96 | 41.35 | — | — |
| Frequencies | 19.97 | +18.6% | 4.22 | 39.81 | +3.7% | 8 / 3 |
| Early veto | 21.51 | +12.3% | 4.22 | 41.94 | -1.4% | 5 / 5 |
| Remember refusals | 20.36 | +17.0% | 4.24 | 40.11 | +3.0% | 5 / 2 |
| Reuse up to 7 times | 18.53 | +24.4% | 4.20 | 37.40 | +9.6% | 7 / 1 |

| History | PostgreSQL | Frequencies | Early veto | Remember refusals | Reuse up to 7 times |
|---|---:|---:|---:|---:|---:|
| manyhidden | 27.51 | 25.81 | 28.91 | 28.91 | 23.42 |
| multifresh | 27.54 | 24.15 | 27.45 | 27.57 | 27.43 |
| multistale | 27.38 | 25.62 | 29.94 | 28.69 | 24.74 |
| newdense | 27.43 | 29.94 | 36.42 | 28.19 | 27.98 |
| newfew | 29.07 | 12.15 | 15.30 | 15.33 | 9.91 |
| newmid | 19.85 | 10.65 | 13.60 | 13.48 | 13.37 |
| newover | 40.30 | 11.07 | 13.73 | 14.01 | 8.90 |
| newpopular | 25.45 | 25.58 | 25.83 | 26.00 | 25.67 |
| newrare | 25.58 | 10.96 | 13.55 | 13.61 | 8.84 |
| newshort | 11.96 | 11.25 | 12.05 | 12.25 | 12.08 |
| newstale | 25.46 | 35.16 | 33.87 | 25.84 | 26.64 |
| newunstable | 26.52 | 27.03 | 26.38 | 26.75 | 26.72 |
| newwarm | 25.45 | 26.08 | 19.94 | 20.33 | 19.64 |
| other | 3.89 | 4.10 | 4.14 | 4.14 | 4.09 |

## 5. Is there another batch? kproofset

I changed tenant and ver after ANALYZE. When the first V batch looks useful, kproof checks for another. If it finds one, it drops both and resumes U. Continuing an open V avoids another root descent. The rule briefly remembers low scores too.

| Build | Prepared, 7 | Saving | Prepared, 8 | New plan, 7 | Saving | Wins / losses ≥5% on 7 |
|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | 27.44 | — | 4.00 | 44.59 | — | — |
| Early veto | 40.60 | -48.0% | 4.32 | 63.54 | -42.5% | 3 / 7 |
| Reuse up to 7 times | 36.45 | -32.8% | 4.32 | 57.72 | -29.4% | 5 / 5 |
| Check continuation | 23.87 | +13.0% | 4.31 | 42.69 | +4.3% | 4 / 0 |

| History | PostgreSQL | Early veto | Reuse up to 7 times | Check continuation |
|---|---:|---:|---:|---:|
| few | 28.58 | 15.55 | 10.32 | 9.93 |
| match | 28.73 | 14.31 | 9.34 | 9.20 |
| p04 | 29.05 | 36.82 | 29.08 | 30.16 |
| p16 | 28.52 | 78.72 | 79.15 | 29.18 |
| p64 | 28.63 | 82.93 | 78.26 | 29.26 |
| p96 | 28.55 | 83.62 | 79.26 | 29.28 |
| partial | 28.43 | 37.80 | 32.40 | 29.39 |
| short | 19.39 | 14.34 | 14.24 | 14.26 |
| sibling | 28.81 | 28.37 | 22.76 | 29.29 |
| sparse | 28.83 | 28.88 | 23.50 | 23.90 |
| stale | 29.19 | 35.71 | 28.89 | 29.39 |
| tail | 22.58 | 30.14 | 30.21 | 23.24 |

## 6. The same first batch at two prices, kpair

I chose this pair after finding a failure. The query stays fixed and the distribution across prefixes changes. The counts come from the trace.

| History | PostgreSQL | Confidence | Early veto | Reuse up to 7 times | Check continuation |
|---|---:|---:|---:|---:|---:|
| multiple | 28.72 | 85.15 | 81.49 | 77.81 | 29.12 |
| single | 28.81 | 15.95 | 15.50 | 10.19 | 10.32 |

In 48 traces on four builds the batch sizes, U endpoint distance (89), probe cost (2 accesses), plan costs (8.30 and 12.59), predicates, row estimates, table and snapshot fields matched. The score was 70.08%. Even Index Searches on klease was two in both. Single had 10 V candidates and one tenant. Multiple had 510 and 64. I checked the trace and counted visible rows separately.

Any deterministic rule using only the matching fields must choose the same path twice. The faster path changes. Adjusting the score cutoff cannot separate these cases. Looking for a continuation of V can.

**single.** First batch sizes were 1141 on U and 10 on V. First-call accesses were 26 for klease, 26 for kproof and 19 for PostgreSQL.

**multiple.** First batch sizes were 1141 on U and 10 on V. First-call accesses were 539 for klease, 26 for kproof and 19 for PostgreSQL.

With equal weights, the better fixed choice of PostgreSQL and klease lost 9.31 µs to picking the better one per history. Checking the next batch saved 9.05 µs against that fixed choice including the check and reuse.

Warmed kproof took 19.72 µs against 28.77 for PostgreSQL and 44.00 for klease. Including preparation gave 38.52 against 46.01 µs for PostgreSQL. The first kproof read still needed seven extra accesses in both cases.

Among the two fixed policies, the least worst loss to the cheaper one per history was 18.62 µs. Choosing klease before a sequence with probability 27.51% reduces worst expected loss to 13.50 µs. Checking for another batch gave a largest observed difference of 0.394 µs. The bound assumes the measured costs stay fixed throughout a sequence.

Varying only the share of multiple, kproof costs less than both fixed choices between 0.3% and 97.9%. This interpolates two history means that include reuse.

## 7. A lower cutoff, ksweep

After validation I reused those 16 queries to compare trying V whenever U has multiple TIDs with cutoffs of 10% and 60%.

| Build | Prepared, 7 | Saving | Prepared, 8 | New plan, 7 | Saving | Wins / losses ≥5% on 7 |
|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | 20.36 | — | 3.99 | 36.50 | — | — |
| Probe V | 21.94 | -7.8% | 4.31 | 42.80 | -17.3% | 8 / 8 |
| Low threshold | 19.85 | +2.5% | 4.25 | 40.35 | -10.5% | 7 / 7 |
| Confidence | 20.18 | +0.9% | 4.25 | 40.29 | -10.4% | 4 / 8 |

- Probe V switched in 15 of 16 histories. Worst time change +124.5%.
- Low threshold switched in 7 of 16 histories. Worst time change +54.4%.
- Confidence switched in 4 of 16 histories. Worst time change +30.4%.

## 8. Changing parameters and repeating calls

### Calls per transaction, ktx

Six more histories. I prepared the query once in one session and timed the server through COMMIT with synchronous_commit off.

| Key | Calls per COMMIT | PostgreSQL | Early veto | Remember refusals | Reuse up to 7 times |
|---:|---:|---:|---:|---:|---:|
| 7 | 1 | 24.49 | 24.37 | 22.55 | 22.50 |
| 7 | 4 | 23.23 | 22.57 | 21.10 | 19.33 |
| 7 | 16 | 22.97 | 22.33 | 20.68 | 18.85 |
| 8 | 1 | 5.54 | 5.70 | 5.79 | 5.74 |
| 8 | 4 | 4.41 | 4.69 | 4.72 | 4.64 |
| 8 | 16 | 4.13 | 4.32 | 4.46 | 4.37 |

### Two plans in one backend, kcross

One statement always uses the built-in node. I ran 384 calls per block in AB BA BA AB order. I averaged the median paired difference per history. Here a negative difference saves time. On PostgreSQL the two sides are identical by design.

| Build | Difference on 7, µs | Difference on 8, µs | Saving on 7 |
|---|---:|---:|---:|
| PostgreSQL | 0.011 | 0.028 | -0.0% |
| Frequencies | 3.088 | 0.348 | -13.0% |
| Early veto | 0.733 | 0.285 | -3.1% |
| Check continuation | -5.690 | 0.253 | +24.0% |

### Alternating parameter values, kstream

Six equally weighted histories, eight control values and one or two keys with many versions. I changed the key share within one prepared statement. For each share I timed three blocks of 400 calls per cluster including array lookup, path selection and result checks. These are measured sequences.

| Updated keys | PostgreSQL | Frequencies | Early veto | Check continuation | Saving for last build |
|---:|---:|---:|---:|---:|---:|
| 0% | 4.09 | 4.31 | 4.34 | 4.37 | -6.8% |
| 5% | 5.28 | 5.67 | 5.73 | 5.16 | +2.3% |
| 10% | 6.49 | 6.91 | 7.19 | 6.09 | +6.2% |
| 25% | 9.99 | 11.05 | 11.34 | 8.49 | +15.0% |
| 50% | 15.87 | 17.60 | 18.48 | 12.41 | +21.8% |
| 100% | 27.50 | 30.41 | 32.23 | 21.02 | +23.6% |

## 9. Further tests

### Fitting the rule and starting the scan, kheld

I used 24 new cases on 2,000 and 20,000 rows. kproof and kfast agree on decisions and search counts. kfast does less work at startup. ksimple keeps that startup, the continuation test and reuse, replacing the table with U ≥ 384 and V ≤ 128.

| Build | Prepared, 7 | Saving | Prepared, 8 | New plan, 7 | Saving | Wins / losses ≥5% on 7 |
|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | 22.65 | — | 4.07 | 39.28 | — | — |
| Frequencies | 22.78 | -0.6% | 4.33 | 44.09 | -12.3% | 14 / 6 |
| Check continuation | 19.01 | +16.1% | 4.34 | 37.60 | +4.3% | 8 / 1 |
| Lighter wrapper | 18.95 | +16.3% | 4.21 | 37.84 | +3.7% | 8 / 3 |
| Two thresholds | 18.51 | +18.2% | 4.26 | 38.10 | +3.0% | 11 / 2 |

On key 7, kproof − kfast was 0.053 µs and ksimple − kfast was -0.441 µs. Positive means kfast was faster. PostgreSQL − kfast was 3.691 µs.

On key 8, kproof − kfast was 0.131 µs and ksimple − kfast was 0.046 µs. Positive means kfast was faster. PostgreSQL − kfast was -0.140 µs.

| History | PostgreSQL | Frequencies | Check continuation | Lighter wrapper | Two thresholds |
|---|---:|---:|---:|---:|---:|
| hidden2 | 29.29 | 49.10 | 30.18 | 30.88 | 30.86 |
| hidden20 | 29.38 | 31.31 | 29.97 | 29.72 | 29.61 |
| known20 | 31.13 | 19.09 | 28.73 | 28.75 | 28.83 |
| long20 | 47.24 | 12.14 | 10.01 | 9.85 | 10.10 |
| low2 | 14.52 | 11.25 | 14.82 | 14.62 | 13.91 |
| low20 | 16.43 | 11.33 | 18.20 | 16.46 | 14.18 |
| medium2 | 19.99 | 12.20 | 15.50 | 15.43 | 15.25 |
| medium20 | 20.58 | 12.33 | 15.87 | 15.28 | 15.38 |
| moderate2 | 27.62 | 28.05 | 21.16 | 21.49 | 20.70 |
| moderate20 | 28.34 | 17.92 | 21.12 | 21.82 | 22.16 |
| narrow2 | 17.66 | 11.93 | 17.97 | 17.87 | 14.28 |
| other2 | 3.93 | 4.32 | 4.12 | 4.09 | 4.03 |
| other20 | 4.23 | 4.31 | 4.29 | 4.14 | 4.20 |
| popular2 | 29.82 | 29.88 | 30.09 | 29.47 | 29.76 |
| popular20 | 29.65 | 29.14 | 29.59 | 29.67 | 29.86 |
| rare2 | 26.48 | 11.44 | 9.47 | 9.53 | 9.42 |
| rare20 | 25.08 | 11.03 | 9.28 | 9.08 | 9.15 |
| short2 | 12.18 | 9.76 | 12.58 | 12.34 | 12.27 |
| split2 | 29.78 | 87.70 | 30.23 | 31.61 | 30.40 |
| split20 | 29.85 | 79.95 | 30.42 | 30.02 | 30.60 |
| tiny2 | 7.20 | 10.98 | 7.52 | 7.41 | 7.33 |
| tricky20 | 18.41 | 16.53 | 19.09 | 18.35 | 19.62 |
| wide2 | 21.65 | 17.52 | 22.39 | 23.38 | 21.58 |
| wide20 | 23.01 | 17.61 | 23.55 | 23.61 | 20.82 |

### Searching prefixes with no matches, ksparse

Exactly one row matched ver = 7. Only the last case refreshed statistics after changing the tenant distribution. Buffer counts are for first execution and times for warmed calls.

| Case | Prefixes | Path | PG accesses | kfast accesses | PG, µs | kfast, µs | Saving |
|---|---:|---|---:|---:|---:|---:|---:|
| a2k1 | 1 | V | 19 | 10 | 28.72 | 9.09 | +68.3% |
| b2k32 | 32 | V | 19 | 18 | 28.50 | 22.76 | +20.1% |
| c2k512 | 512 | V | 19 | 17 | 28.33 | 27.58 | +2.7% |
| d20k1 | 1 | V | 20 | 11 | 28.21 | 9.09 | +67.8% |
| e20k16 | 16 | V | 20 | 41 | 28.44 | 28.40 | +0.1% |
| f20k128 | 128 | V | 20 | 86 | 28.25 | 32.92 | -16.5% |
| g20k1024 | 1024 | V | 20 | 83 | 28.29 | 160.69 | -468.1% |
| h20k4096 | 4096 | V | 20 | 84 | 28.13 | 169.80 | -503.6% |
| i20kfresh | 4096 | U | 20 | 20 | 28.77 | 28.72 | +0.2% |

With the sparsest stale statistics, finding one match took 6.0 times as long as PostgreSQL. V had a small first batch and no further match. Proving that was expensive. Refreshing the prefix count prevented the switch here.

### Is the average share enough? kstream

I enumerated 46,656 assignments of the measured shares across six equally busy histories. Some histories can receive more lookups of long version chains. I compare with the same assignment on PostgreSQL.

| Overall share | Worst | Equal shares | Best | Assignments |
|---:|---:|---:|---:|---:|
| 5% | -5.3% | +2.3% | +12.6% | 171 |
| 10% | -5.1% | +6.2% | +25.3% | 421 |
| 25% | -3.6% | +15.0% | +43.4% | 897 |
| 50% | -2.1% | +21.8% | +43.3% | 396 |

At 10% overall the worst assignment is split 50%, stale 10%. The best is dual 10%, rare 50%. The other histories receive no requests for long chains. These are attainable limits on the observed medians. Sampling uncertainty is separate.

With only updated keys, rare skipped 87.50% of U searches and dual skipped 0.08%. Alternating two keys evicts them from a single slot. The gain for one repeated value can disappear.

### Wrapper cost in a stream, kmixed

I ran the same six queries in six new rounds. The lighter wrapper passes through the child slot. The simpler rule checks U ≥ 384, V ≤ 128 and continuation. All three builds limit reuse.

| Updated keys | PG | Continuation | Lighter wrapper | Two thresholds | Lighter wrapper saving |
|---:|---:|---:|---:|---:|---:|
| 0% | 4.08 | 4.38 | 4.23 | 4.19 | -3.6% |
| 5% | 5.34 | 5.17 | 5.08 | 5.02 | +4.8% |
| 10% | 6.51 | 6.04 | 5.90 | 5.91 | +9.4% |
| 25% | 10.03 | 8.49 | 8.44 | 8.35 | +15.8% |
| 50% | 15.81 | 12.42 | 12.32 | 12.29 | +22.0% |
| 100% | 27.47 | 20.88 | 20.81 | 20.77 | +24.3% |

I enumerated 46,656 assignments of the measured shares across six equally busy histories. Some histories can receive more lookups of long version chains. I compare with the same assignment on PostgreSQL.

| Overall share | Worst | Equal shares | Best | Assignments |
|---:|---:|---:|---:|---:|
| 5% | -3.6% | +4.8% | +15.5% | 171 |
| 10% | -3.1% | +9.4% | +26.4% | 421 |
| 25% | -2.4% | +15.8% | +45.7% | 897 |
| 50% | -1.6% | +22.0% | +44.6% | 396 |

At 10% overall the worst assignment is popular 50%, split 10%. The best is dual 10%, rare 50%. The other histories receive no requests for long chains. These are attainable limits on the observed medians. Sampling uncertainty is separate.

### What reaches the client? kwire

Ten histories, six clusters per build. A synchronous libpq client uses one Unix socket per cluster. I prepared the same SQL under two names. Each condition and arm has four blocks. The timer includes parameters, replies and row checks. I used autocommit or included BEGIN and COMMIT once per 160 calls. Connection, preparation and warm-up are outside the timer.

In auto mode the experimental node appeared in 60 of 60 warmed kauto plans. With selection enabled I counted 307680 generic and 300 custom executions, including warm-up and EXPLAIN.

The paired estimate averages median differences within one connection over histories. The other estimate compares medians on separate builds. A/A compares two names for the query on unmodified PostgreSQL.

| Plan | Calls per transaction | Key 7 | PG, µs | kauto, µs | Paired saving | vs PG | A/A |
|---|---:|---:|---:|---:|---:|---:|---:|
| Generic | 1 | 0% | 88.62 | 89.08 | +0.2% | -0.5% | +1.0% |
| Generic | 1 | 10% | 90.64 | 91.32 | -0.9% | -0.7% | +0.1% |
| Generic | 1 | 50% | 99.47 | 101.04 | -2.2% | -1.6% | +0.3% |
| Generic | 1 | 100% | 109.12 | 112.69 | -3.6% | -3.3% | -0.1% |
| Generic | 160 | 0% | 85.43 | 85.96 | -1.0% | -0.6% | +0.4% |
| Generic | 160 | 10% | 88.06 | 88.74 | -1.3% | -0.8% | +0.0% |
| Generic | 160 | 50% | 96.61 | 98.32 | -2.2% | -1.8% | -0.2% |
| Generic | 160 | 100% | 106.53 | 108.81 | -2.4% | -2.1% | -0.2% |

Compare small differences with A/A and both estimates. Opposite signs or results close to A/A leave the order open. This test used a local synchronous client on one VM.

### A limit inside the B-tree, kcapreplay

I allowed four steps in total for probing V and looking for a continuation. A primitive search start and a move to a neighbouring leaf each count once. On the fifth attempt I drop V and run U. This can miss a good switch. It leaves work inside a page, internal pages and V scans started from a hint outside the cap.

| Build | Prepared, 7 | Saving | Prepared, 8 | New plan, 7 | Saving | Wins / losses ≥5% on 7 |
|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | 30.39 | — | 4.33 | 49.51 | — | — |
| Limit V | 27.06 | +10.9% | 4.48 | 46.41 | +6.3% | 2 / 3 |

| History | PostgreSQL | Limit V |
|---|---:|---:|
| a2k1 | 31.13 | 9.59 |
| b2k32 | 30.15 | 33.75 |
| c2k512 | 30.77 | 30.20 |
| d20k1 | 29.71 | 10.19 |
| e20k16 | 31.42 | 34.35 |
| f20k128 | 29.62 | 30.99 |
| g20k1024 | 30.08 | 31.37 |
| h20k4096 | 30.84 | 30.86 |
| i20kfresh | 29.78 | 32.29 |

On a fresh replay with 4,096 prefixes the first selection took 29 accesses against 20 for PostgreSQL. Warmed time was 30.86 against 30.84 µs. Without the limit, separate clusters took 169.80 µs.

### Twelve more histories, klimit

I measured native, uncapped kauto and capped kbound the same way on 4,000 and 28,000 rows. I deliberately included many difficult sparse prefixes.

| Build | Prepared, 7 | Saving | Prepared, 8 | New plan, 7 | Saving | Wins / losses ≥5% on 7 |
|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | 27.87 | — | 4.42 | 47.53 | — | — |
| Uncapped | 61.03 | -119.0% | 4.52 | 83.11 | -74.9% | 5 / 5 |
| Limit V | 23.63 | +15.2% | 4.51 | 43.87 | +7.7% | 3 / 2 |

| History | PostgreSQL | Uncapped | Limit V |
|---|---:|---:|---:|
| current28 | 31.44 | 30.54 | 30.56 |
| high28 | 31.13 | 248.09 | 34.11 |
| high4 | 31.44 | 47.54 | 32.30 |
| narrow4 | 29.27 | 15.50 | 15.44 |
| other28 | 4.34 | 4.59 | 4.42 |
| several28 | 31.09 | 30.73 | 33.15 |
| several4 | 32.15 | 44.51 | 31.54 |
| short28 | 19.01 | 17.37 | 19.37 |
| single28 | 30.95 | 9.73 | 9.65 |
| single4 | 28.83 | 9.68 | 9.96 |
| small28 | 32.96 | 30.76 | 31.41 |
| top28 | 31.82 | 243.26 | 31.64 |

**Uncapped.** The largest loss was on high28, with a time change of +696.9% against PostgreSQL. The interval for mean savings across resampled paired rounds was -149.5% to -103.9%.

**Limit V.** The largest loss was on high28, with a time change of +9.6% against PostgreSQL. The interval for mean savings across resampled paired rounds was +8.2% to +19.4%.

### How many leaves did V visit? kpristine

I recorded the scans before installing diagnostic extensions or counting visible rows. Each SQL prefix through the second control read matched ksparse, kpair or klimitchecks. I mapped leaf links afterwards.

The diagnostic builds log page numbers in `_bt_readpage` and direct calls to `_bt_checkkeys`. I compared both directions of the pageinspect links with pgstatindex counts and checked that a capped walk matched the start of the uncapped one. The table covers the first V probe before heap fetches.

| History | Matches | V leaves | Uncapped visits | Capped | Key checks before → after | Final path |
|---|---:|---:|---:|---:|---:|---|
| d20k1 | 1 | 117 | 2 | 2 | 8 → 8 | V |
| decoy | 2 | 136 | 76 | 4 | 20427 → 786 | U |
| e20k16 | 1 | 122 | 17 | 4 | 23 → 11 | U |
| f20k128 | 1 | 135 | 74 | 4 | 18679 → 257 | U |
| g20k1024 | 1 | 135 | 74 | 4 | 19851 → 641 | U |
| h20k4096 | 1 | 136 | 75 | 4 | 20058 → 785 | U |
| i20kfresh | 1 | 136 | 0 | 0 | 0 → 0 | U |
| late | 1 | 136 | 76 | 4 | 20426 → 785 | U |
| multiple | 510 | 21 | 2 | 2 | 67 → 67 | U |
| single | 10 | 18 | 2 | 2 | 16 → 16 | V |

At 4,096 prefixes the uncapped scan made 2 primitive starts and 73 lateral moves. The capped counts were 2 and 2. Refreshing statistics in i20kfresh prevented the wrapper. In decoy the early match belonged to another row. The requested one came later.

### How many choices should I keep? kmany

Within one transaction I alternated keys with concurrent uncommitted changes. Each entry allows seven reuses with matching parameters, indexes and snapshot fields. Both builds cap B-tree work. This table uses only updated keys. See kmany.csv for all six shares.

| Keys | PG | One slot | Four slots | U skipped, one | U skipped, four | Four vs PG |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 31.91 | 9.57 | 9.67 | 87.5% | 87.5% | +69.7% |
| 2 | 31.34 | 14.48 | 10.36 | 0.1% | 87.5% | +66.9% |
| 3 | 29.76 | 12.37 | 9.58 | 42.2% | 87.4% | +67.8% |
| 4 | 29.88 | 15.44 | 10.06 | 0.0% | 87.4% | +66.3% |
| 5 | 29.37 | 14.34 | 11.85 | 0.1% | 50.3% | +59.6% |
| 8 | 29.28 | 14.59 | 14.92 | 0.0% | 0.3% | +49.0% |

### Client in auto mode, continuation check · kwire

| Calls per transaction | Key 7 | PG, µs | Test, µs | vs PG | Paired saving | Paired interval | A/A | Losses ≥5% |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0% | 88.65 | 89.06 | -0.5% | -0.9% | -1.3% … -0.4% | -0.3% | 0 / 10 |
| 1 | 10% | 90.70 | 91.96 | -1.4% | -1.3% | -1.8% … -0.9% | +0.1% | 0 / 10 |
| 1 | 50% | 99.16 | 101.52 | -2.4% | -2.9% | -3.5% … -2.4% | +0.0% | 2 / 10 |
| 1 | 100% | 109.16 | 114.05 | -4.5% | -4.4% | -4.9% … -3.7% | +0.2% | 3 / 10 |
| 160 | 0% | 85.66 | 85.94 | -0.3% | -1.0% | -1.4% … -0.6% | +0.1% | 0 / 10 |
| 160 | 10% | 87.81 | 88.60 | -0.9% | -1.7% | -2.2% … -1.3% | +0.4% | 0 / 10 |
| 160 | 50% | 96.30 | 98.49 | -2.3% | -2.6% | -3.1% … -2.0% | -0.1% | 1 / 10 |
| 160 | 100% | 106.65 | 109.03 | -2.2% | -2.6% | -3.3% … -2.1% | -0.2% | 1 / 10 |

I resampled paired rounds 1,500 times within each equally weighted history. Losses use the within-session difference per history. For separate builds and forced generic plans see kwire-summary.csv.

### Client in auto mode, limit and four slots · kwirelimit

I used eight cases and four rounds including sparse prefixes, a newly frequent value and a cheap V. The cases differ from kwire. Each build runs identical SQL with selection enabled and disabled.

| Calls per transaction | Key 7 | PG, µs | Test, µs | vs PG | Paired saving | Paired interval | A/A | Losses ≥5% |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0% | 97.76 | 98.53 | -0.8% | -0.7% | -1.3% … -0.1% | -0.2% | 0 / 8 |
| 1 | 10% | 100.28 | 102.02 | -1.7% | -0.5% | -1.7% … +0.2% | +0.5% | 0 / 8 |
| 1 | 50% | 111.89 | 115.21 | -3.0% | -2.5% | -3.5% … -1.4% | -0.2% | 0 / 8 |
| 1 | 100% | 125.41 | 131.94 | -5.2% | -3.9% | -4.8% … -2.4% | +0.6% | 2 / 8 |
| 160 | 0% | 94.78 | 95.79 | -1.1% | -0.7% | -1.4% … -0.2% | -0.4% | 0 / 8 |
| 160 | 10% | 97.63 | 98.79 | -1.2% | -0.6% | -1.3% … -0.1% | +0.3% | 0 / 8 |
| 160 | 50% | 108.91 | 111.69 | -2.6% | -1.6% | -2.2% … -0.7% | -0.1% | 0 / 8 |
| 160 | 100% | 123.27 | 126.52 | -2.6% | -1.5% | -2.2% … -0.6% | -0.3% | 0 / 8 |

I resampled paired rounds 1,500 times within each equally weighted history. Losses use the within-session difference per history. For separate builds and forced generic plans see kwirelimit-summary.csv.

### The same plan through three interfaces, kdiff

I turned kauto on and off in one session on six kwire cases, with four new clusters per build and history. Each transaction has 256 calls. BEGIN and COMMIT are outside the timer. Only kphase, kdiff and kmechanism use the timing extension. Executor time covers start, run, finish and end. CPU time covers the backend over the block. The measures overlap.

Signed values are changes in µs per call when enabling selection. A negative value saves time. A/A uses unmodified PostgreSQL. Pipeline and SPI values divide a block by 256. A single reply can take longer.

| Key | Method | Client off | Client on | Δ client | Δ executor | Δ CPU | Δ client A/A |
|---:|---|---:|---:|---:|---:|---:|---:|
| 7 | Sequential | 106.51 | 108.89 | +2.64 | +1.79 | +2.47 | -0.46 |
| 7 | Pipeline | 24.52 | 18.50 | -6.00 | -5.97 | -5.86 | +0.24 |
| 7 | SPI loop | 24.11 | 18.56 | -5.68 | -5.51 | -5.63 | -0.45 |
| 8 | Sequential | 84.48 | 85.57 | +0.87 | +0.76 | +0.87 | +0.28 |
| 8 | Pipeline | 5.26 | 5.55 | +0.25 | +0.21 | +0.24 | +0.00 |
| 8 | SPI loop | 4.98 | 5.03 | +0.07 | +0.12 | +0.06 | -0.04 |

For key 7 these are U searches and TIDs actually passed to the executor per synchronous call with selection on. A scan can read the first batch from U and then return only V TIDs.

| Case | U searches | U TIDs | V TIDs | Δ sync | Δ pipeline | Δ SPI | Δ sync ExecutorRun |
|---|---:|---:|---:|---:|---:|---:|---:|
| hidden2 | 1.000 | 1181.000 | 0.000 | -1.82 | -0.60 | +0.04 | -0.77 |
| medium2 | 1.000 | 0.000 | 14.000 | +16.11 | -3.47 | -3.96 | +5.16 |
| other2 | 1.000 | 1.000 | 0.000 | +0.93 | +0.03 | +0.07 | -0.06 |
| rare2 | 0.125 | 0.000 | 4.000 | +0.67 | -16.48 | -15.66 | -11.99 |
| rare20 | 0.125 | 0.000 | 1.000 | -1.74 | -15.80 | -15.28 | -11.66 |
| split2 | 1.000 | 1189.000 | 0.000 | +1.71 | +0.33 | +0.74 | +1.13 |

### Memory

On this build a B-tree batch holds 1358 entries of 10 bytes. A plain scan reserves 13,656 bytes including metadata even for one match. One positive hint with cleanup takes 168 bytes, four sharing a callback take 608 and the negative hint takes 12. The executor structure takes 376 bytes including 264 for CustomScanState. These are individual sizeof values. Child nodes, contexts and allocator overhead are extra.

### Predicting time saved, kfrontier

I selected six U ranges and four V ranges after kheld. All 24 queries were new. Three builds shared the limit, four slots and early veto. kcache used the Wilson table, ksmall U ≥ 384 and V ≤ 128. For kline I fitted time saved on 36 training histories and calibrated overestimation on 18 more. The timer includes feature collection and selection.

With a correction of 1.085 µs, kline requires 0.022356 × U − 0.070247 × V − 11.059065 > 0, U ≥ 384 and 1 ≤ V ≤ 128. If the estimate is already nonpositive at V = 1 I skip V entirely. The fit belongs to this machine and grid.

| Build | Prepared, 7 | Saving | Prepared, 8 | New plan, 7 | Saving | Wins / losses ≥5% on 7 |
|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | 20.89 | — | 4.33 | 39.60 | — | — |
| Confidence and limit | 17.96 | +14.0% | 4.46 | 39.16 | +1.1% | 12 / 2 |
| Thresholds and limit | 18.20 | +12.9% | 4.54 | 40.51 | -2.3% | 13 / 6 |
| Time estimate | 17.88 | +14.4% | 4.68 | 41.34 | -4.4% | 13 / 2 |

**Thresholds and limit against Confidence and limit.** Savings -1.3%, descriptive interval -3.4% to +2.6%.

**Time estimate against Confidence and limit.** Savings +0.4%, descriptive interval -3.3% to +4.1%.

**Time estimate against Thresholds and limit.** Savings +1.7%, descriptive interval -2.5% to +4.4%.

| History | PostgreSQL | Confidence and limit | Thresholds and limit | Time estimate |
|---|---:|---:|---:|---:|
| u1v1 | 15.76 | 14.53 | 16.47 | 15.31 |
| u1v2 | 15.03 | 15.06 | 17.06 | 14.91 |
| u1v3 | 14.88 | 14.86 | 18.21 | 14.79 |
| u1v4 | 16.92 | 15.35 | 21.85 | 15.00 |
| u2v1 | 17.05 | 17.82 | 15.17 | 15.28 |
| u2v2 | 18.55 | 17.93 | 16.51 | 18.24 |
| u2v3 | 18.80 | 16.84 | 19.90 | 17.30 |
| u2v4 | 17.45 | 17.52 | 25.23 | 17.39 |
| u3v1 | 20.33 | 18.84 | 14.52 | 15.32 |
| u3v2 | 19.48 | 20.75 | 16.51 | 18.59 |
| u3v3 | 19.18 | 18.87 | 18.29 | 20.21 |
| u3v4 | 20.61 | 19.83 | 22.97 | 19.44 |
| u4v1 | 20.30 | 14.98 | 15.27 | 17.21 |
| u4v2 | 21.43 | 15.39 | 15.31 | 15.27 |
| u4v3 | 20.96 | 22.12 | 21.42 | 21.41 |
| u4v4 | 23.08 | 21.59 | 21.47 | 22.80 |
| u5v1 | 25.46 | 15.41 | 15.06 | 15.19 |
| u5v2 | 22.89 | 17.27 | 16.24 | 16.63 |
| u5v3 | 24.18 | 24.77 | 19.66 | 19.34 |
| u5v4 | 23.52 | 24.00 | 22.54 | 28.29 |
| u6v1 | 26.96 | 9.77 | 9.82 | 9.82 |
| u6v2 | 26.09 | 10.48 | 10.52 | 10.58 |
| u6v3 | 26.85 | 21.04 | 20.90 | 25.09 |
| u6v4 | 25.62 | 26.05 | 25.97 | 25.80 |

### Which switches did the rules decline? kfrontier

In 22 of 24 histories ksmall actually switched to V, paying for both batches and all checks. The others have no measured alternative here. For each rule I label a win using the same ksmall saving of more than 5% against PostgreSQL. Losses start at 5% slower. Smaller differences count as neither. Each rule has its own measured time with all costs included.

| Rule | Chose V | Wins chosen | Losses chosen | Wins missed | Losses avoided | Paid for V then declined | Rule time |
|---|---:|---:|---:|---:|---:|---:|---:|
| Confidence and limit | 7 | 7 | 0 | 5 | 6 | 3 | 17.43 |
| Thresholds and limit | 22 | 12 | 6 | 0 | 0 | 0 | 17.70 |
| Time estimate | 12 | 11 | 0 | 1 | 6 | 6 | 17.30 |

In 3 cases the four individual rounds split evenly on the label. See frontier-decisions.csv for results without those cases. The observed switches can differ from other traffic. Counting correct decisions alone misses the cost of checking and declining.

### Near the threshold on the client, kwireedge

I chose one kfrontier case per U range before this run. Four clusters per case and build used a local client with automatic planning. Connection and preparation are outside the timer.

| Calls per transaction | Key 7 | PostgreSQL | Confidence | Two thresholds | Time estimate |
|---:|---:|---:|---:|---:|---:|
| 1 | 0% | 98.08 | 98.99 | 98.38 | 98.09 |
| 1 | 10% | 100.53 | 101.02 | 102.38 | 101.90 |
| 1 | 50% | 107.95 | 111.00 | 118.51 | 113.19 |
| 1 | 100% | 117.53 | 122.35 | 141.39 | 126.13 |
| 160 | 0% | 94.71 | 95.27 | 95.69 | 95.11 |
| 160 | 10% | 96.97 | 97.41 | 100.20 | 98.07 |
| 160 | 50% | 104.35 | 107.74 | 120.41 | 111.03 |
| 160 | 100% | 114.13 | 118.47 | 137.00 | 121.92 |

### Does the gain survive on the same six cases?

I used just the six kfrontier histories repeated in kwireedge. On key 7 the SPI and client EXPLAIN paths matched in every round. The same builds and histories have equal weight. SPI forces a generic plan inside a transaction. The other three columns use the client. Each reference is PostgreSQL in a separate cluster in the same mode.

| Build | V out of 6 | SPI | Generic, 160 | Auto, 160 | Auto, 1 | SPI wins ≥5% | Of those, auto wins ≥5% | Of those, auto losses ≥5% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Confidence and limit | 2 | +19.1% | -3.4% | -3.8% | -4.1% | 3 | 0 | 2 |
| Thresholds and limit | 6 | +17.7% | -16.5% | -20.0% | -20.3% | 3 | 0 | 3 |
| Time estimate | 3 | +16.9% | -5.2% | -6.8% | -7.3% | 4 | 0 | 3 |

The 160-call mode uses one transaction with synchronous replies. Autocommit uses one transaction per call. The comparison mixes grouping, SPI and protocol changes. See transfer.csv for the paired check and control key 8.

### Is batch storage responsible? kmechanism

I repeated the diagnostic comparison on six histories. The off arm uses an ordinary scan. kpool changes storage, kcache changes selection and kplus changes both. Each entry is the change in µs per call on key 7 within one session, including diagnostic timers. A negative change saves time.

| Method | Build | Δ client | Δ executor | Δ start | Δ run | Δ end | Δ CPU |
|---|---|---:|---:|---:|---:|---:|---:|
| One at a time | PG · A/A | -0.50 | 0.14 | -0.03 | 0.11 | 0.02 | 0.10 |
| One at a time | kcache | 2.68 | 2.17 | 0.82 | -3.34 | 4.60 | 2.96 |
| One at a time | kpool | -1.29 | -0.66 | -0.03 | -0.44 | -0.20 | -0.26 |
| One at a time | kplus | -9.57 | -7.73 | 0.74 | -8.68 | 0.19 | -7.26 |
| Pipeline | PG · A/A | 0.08 | 0.16 | 0.00 | 0.17 | -0.01 | 0.08 |
| Pipeline | kcache | -7.04 | -7.04 | 0.17 | -8.23 | 1.02 | -6.93 |
| Pipeline | kpool | -0.58 | -0.56 | -0.02 | -0.38 | -0.16 | -0.54 |
| Pipeline | kplus | -9.63 | -9.56 | 0.16 | -9.58 | -0.15 | -9.52 |
| SPI loop | PG · A/A | 0.28 | 0.46 | 0.02 | 0.44 | -0.01 | 0.29 |
| SPI loop | kcache | -6.19 | -5.85 | 0.17 | -7.18 | 1.22 | -6.18 |
| SPI loop | kpool | -0.88 | -0.55 | -0.02 | -0.34 | -0.17 | -0.87 |
| SPI loop | kplus | -8.70 | -8.41 | 0.17 | -8.89 | 0.32 | -8.62 |

I compared ExecutorEnd on three histories where a previous test switched paths. The Slab contexts keep only free 48 KiB blocks. Active contexts belong to scan memory. At normal completion at most two free contexts stay in the backend.

| History | Δ end kcache | Δ end kplus | Δ client kcache | Δ client kplus |
|---|---:|---:|---:|---:|
| rare2 | 8.38 | 0.46 | -4.34 | -22.45 |
| rare20 | 9.00 | 0.48 | 0.18 | -22.25 |
| medium2 | 9.70 | 0.47 | 20.02 | -9.51 |

The timers cannot separate libc, system calls and the hypervisor. Allocation can change locality too. The full difference cannot be assigned to a single free operation.

### Batch storage with the original plan, kperf

I compared four builds on 12 histories in auto mode without in-server timers. I divided the time to receive and check a block by 120. Autocommit runs calls individually. The other modes include BEGIN and COMMIT once per block. After preparation and warm-up I timed 2,949,120 checked replies. In a pipeline individual calls can wait longer than the block average.

kcache selects an index with a confidence threshold, four steps and four slots. kpool keeps the original plan and reuses batch storage. kplus combines them. Each build has its own clusters. The last column compares two statements in the same backend with identical storage and different selection.

| Mode | Key 7 | PG | kcache | kpool | kplus | vs PG | vs kpool | Paired selection |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Autocommit | 0% | 97.72 | 98.35 | 97.35 | 98.20 | -0.5% | -0.9% | +0.7% |
| Autocommit | 10% | 100.42 | 101.15 | 99.59 | 99.97 | +0.4% | -0.4% | -0.0% |
| Autocommit | 50% | 111.18 | 113.78 | 110.13 | 106.79 | +3.9% | +3.0% | +3.0% |
| Autocommit | 100% | 123.44 | 129.22 | 121.49 | 114.65 | +7.1% | +5.6% | +6.7% |
| Sequential, 120 per transaction | 0% | 94.91 | 95.70 | 94.90 | 95.55 | -0.7% | -0.7% | -0.9% |
| Sequential, 120 per transaction | 10% | 97.24 | 98.46 | 96.64 | 97.06 | +0.2% | -0.4% | +0.4% |
| Sequential, 120 per transaction | 50% | 108.50 | 110.77 | 106.69 | 103.54 | +4.6% | +3.0% | +3.2% |
| Sequential, 120 per transaction | 100% | 120.99 | 123.61 | 118.33 | 110.72 | +8.5% | +6.4% | +7.5% |
| Pipeline of 8 | 0% | 18.02 | 18.52 | 18.01 | 18.15 | -0.7% | -0.8% | -2.2% |
| Pipeline of 8 | 10% | 20.41 | 20.84 | 20.17 | 19.87 | +2.6% | +1.5% | +2.1% |
| Pipeline of 8 | 50% | 30.61 | 27.91 | 29.42 | 24.88 | +18.7% | +15.4% | +16.4% |
| Pipeline of 8 | 100% | 41.96 | 36.54 | 40.49 | 31.06 | +26.0% | +23.3% | +24.0% |
| Pipeline of 120 | 0% | 7.89 | 8.21 | 7.75 | 7.96 | -0.8% | -2.7% | -2.0% |
| Pipeline of 120 | 10% | 10.40 | 10.16 | 10.11 | 9.47 | +9.0% | +6.3% | +7.5% |
| Pipeline of 120 | 50% | 19.80 | 16.68 | 19.36 | 14.56 | +26.4% | +24.8% | +25.4% |
| Pipeline of 120 | 100% | 31.48 | 25.37 | 30.58 | 20.49 | +34.9% | +33.0% | +32.9% |

### How often did the switch lose? kperf

Both kplus and kpool reuse blocks. The intervals use 1,500 resamples of paired rounds within each history. Wins and losses count differences of at least 5% between builds. A/A uses two names for the same query on kpool.

| Mode | Key 7 | Saved, µs | Interval vs kpool | Paired interval | A/A | Wins / losses | Worst case |
|---|---:|---:|---:|---:|---:|---:|---|
| Autocommit | 10% | -0.383 | -1.3% … +0.5% | -0.6% … +0.8% | +0.2% | 0 / 1 | neighbor · -5.1% |
| Autocommit | 100% | 6.847 | +4.1% … +6.7% | +5.3% … +7.3% | +0.1% | 6 / 1 | neighbor · -5.3% |
| Sequential, 120 per transaction | 10% | -0.428 | -1.2% … +0.8% | -0.4% … +1.1% | +0.3% | 0 / 0 | small · -4.1% |
| Sequential, 120 per transaction | 100% | 7.607 | +5.1% … +7.4% | +6.8% … +8.3% | +0.5% | 6 / 0 | neighbor · -4.5% |
| Pipeline of 8 | 10% | 0.302 | -0.2% … +4.6% | +0.8% … +3.6% | +0.1% | 3 / 3 | neighbor · -6.3% |
| Pipeline of 8 | 100% | 9.433 | +21.4% … +24.7% | +22.5% … +25.4% | -0.0% | 6 / 1 | neighbor · -9.3% |
| Pipeline of 120 | 10% | 0.641 | +3.6% … +8.8% | +5.3% … +9.1% | +1.0% | 5 / 3 | neighbor · -13.0% |
| Pipeline of 120 | 100% | 10.086 | +29.7% … +35.2% | +30.3% … +35.2% | -0.4% | 6 / 3 | small · -11.2% |

**kpool** retained 48.17 to 48.17 KiB per backend after DEALLOCATE ALL. In 48 warmed plan checks for key 7 it chose V 0 times.

**kplus** retained 48.17 to 96.34 KiB per backend after DEALLOCATE ALL. In 48 warmed plan checks for key 7 it chose V 24 times.

pg_backend_memory_contexts includes headers. Active scans can use more. At 98,656 bytes each, 1,000 warmed backends would retain about 94 MiB. I did not run that many concurrently. No rows are cached. I checked replies and retained contexts with three open cursors, savepoint rollback and 96 expression errors in each of 16 clusters. Other modes could behave differently.

### Storage, selection and order

For each history I compared selection savings with ordinary allocation (PG − kcache) and with reuse (kpool − kplus). The second saving minus the first is their interaction in µs. A positive value favours selection with reuse. This comparison alone cannot isolate any one function.

| Mode | Key 7 | Original storage | Reuse | Difference and interval | Positive differences |
|---|---:|---:|---:|---:|---:|
| Autocommit | 10% | -0.73 | -0.38 | 0.35 (-0.56 … 2.32) | 6 of 12 |
| Autocommit | 100% | -5.78 | 6.85 | 12.63 (9.36 … 14.60) | 9 of 12 |
| Sequential, 120 per transaction | 10% | -1.22 | -0.43 | 0.80 (-0.25 … 2.83) | 6 of 12 |
| Sequential, 120 per transaction | 100% | -2.62 | 7.61 | 10.22 (8.11 … 12.47) | 7 of 12 |
| Pipeline of 8 | 10% | -0.43 | 0.30 | 0.73 (0.35 … 1.48) | 8 of 12 |
| Pipeline of 8 | 100% | 5.41 | 9.43 | 4.02 (2.10 … 5.62) | 7 of 12 |
| Pipeline of 120 | 10% | 0.24 | 0.64 | 0.40 (0.10 … 0.90) | 9 of 12 |
| Pipeline of 120 | 100% | 6.10 | 10.09 | 3.98 (2.03 … 5.23) | 9 of 12 |

I compared two statement names in one backend on kplus, then subtracted the same comparison on kpool, where both run the same algorithm. The bias may differ by build. AB and BA pair blocks with the same key order. A keeps the original path and B enables selection. Each 120-call block has its own timer.

| Mode | Key 7 | Paired effect | A/A | Adjusted and interval | AB | BA |
|---|---:|---:|---:|---:|---:|---:|
| Autocommit | 0% | 0.72 | 1.64 | -0.93 (-1.99 … -0.07) | -0.57 | -1.45 |
| Autocommit | 10% | -0.04 | 0.17 | -0.20 (-1.07 … 0.82) | -0.14 | -0.73 |
| Autocommit | 50% | 3.26 | -0.04 | 3.30 (2.21 … 4.37) | 2.76 | 3.82 |
| Autocommit | 100% | 8.19 | 0.10 | 8.09 (6.35 … 9.25) | 7.42 | 8.44 |
| Pipeline of 120 | 0% | -0.16 | 0.02 | -0.18 (-0.46 … 0.06) | 0.01 | -0.44 |
| Pipeline of 120 | 10% | 0.76 | 0.10 | 0.66 (0.32 … 0.91) | 0.66 | 0.67 |
| Pipeline of 120 | 50% | 4.95 | 0.17 | 4.78 (4.26 … 5.47) | 4.71 | 4.83 |
| Pipeline of 120 | 100% | 10.07 | -0.14 | 10.21 (8.48 … 11.23) | 9.19 | 10.15 |

Both tables use µs per call. AB and BA use their own controls and separate medians, so their average can differ from the combined estimate. Intervals use the central 95% of 2,000 resamples of four rounds within each history, keeping builds together. Shares always ran in the order 0, 10, 50, 100%. AB and BA cannot test carryover between shares. See kperf-contrasts.csv and kperf-contrasts-by-case.csv.

### What does it cost to stay on U? kperf

I grouped histories by a separate EXPLAIN for key 7 before timing. On both selecting builds across all four rounds, 6 histories kept U and 6 chose V. Mixed observations accounted for 0 histories. These are mean µs saved per call going from kpool to kplus with reuse on both sides.

| Mode | Key 7 | Kept U | Chose V | All | When selection saves time |
|---|---:|---:|---:|---:|---|
| Autocommit | 10% | -1.806 | 1.040 | -0.383 | V histories > 63.5% |
| Autocommit | 100% | -2.713 | 16.407 | 6.847 | V histories > 14.2% |
| Sequential, 120 per transaction | 10% | -1.916 | 1.060 | -0.428 | V histories > 64.4% |
| Sequential, 120 per transaction | 100% | -2.106 | 17.319 | 7.607 | V histories > 10.8% |
| Pipeline of 8 | 10% | -0.668 | 1.272 | 0.302 | V histories > 34.4% |
| Pipeline of 8 | 100% | -1.087 | 19.953 | 9.433 | V histories > 5.2% |
| Pipeline of 120 | 10% | -0.427 | 1.710 | 0.641 | V histories > 20.0% |
| Pipeline of 120 | 100% | -1.182 | 21.354 | 10.086 | V histories > 5.2% |

The V share counts calls to histories where this choice was observed on key 7. Histories have equal weight within each group. This share differs from the fraction of requests for key 7. The condition uses two group means. The timer logs no per-call paths. Group membership may itself cost time to learn. See kperf-paths.csv for the paired check.

### Same overall share on different tables

Each history receives the same number of calls. Its local share of key 7 can be 0, 10, 50 or 100%. For each overall share I find the exact range of percentage savings over the measured medians. I use the enabled arm on each build. This measures sensitivity to the mix without allowing for measurement error.

| Stage and build | Mode | Key 7 | Assignments | Worst | Equal shares | Best |
|---|---|---:|---:|---:|---:|---:|
| kwire · kauto vs native | Autocommit | 10% | 1316 | -2.6% | -1.4% | +0.1% |
| kwire · kauto vs native | Autocommit | 50% | 10213 | -5.1% | -2.4% | -0.2% |
| kwire · kauto vs native | Sequential, 160 per transaction | 10% | 1316 | -2.6% | -0.9% | +0.0% |
| kwire · kauto vs native | Sequential, 160 per transaction | 50% | 10213 | -3.5% | -2.3% | +0.4% |
| kwirelimit · kcache vs native | Autocommit | 10% | 281 | -2.6% | -1.7% | -0.4% |
| kwirelimit · kcache vs native | Autocommit | 50% | 1107 | -5.6% | -3.0% | -1.2% |
| kwirelimit · kcache vs native | Sequential, 160 per transaction | 10% | 281 | -2.1% | -1.2% | -0.5% |
| kwirelimit · kcache vs native | Sequential, 160 per transaction | 50% | 1107 | -3.7% | -2.6% | -0.7% |
| kperf · kplus vs native | Autocommit | 10% | 7591 | -1.1% | +0.4% | +4.3% |
| kperf · kplus vs native | Autocommit | 50% | 134773 | -1.3% | +3.9% | +8.5% |
| kperf · kplus vs native | Pipeline of 120 | 10% | 7591 | -3.5% | +9.0% | +33.5% |
| kperf · kplus vs native | Pipeline of 120 | 50% | 134773 | -0.3% | +26.4% | +51.7% |
| kperf · kplus vs kpool | Autocommit | 10% | 7591 | -1.8% | -0.4% | +3.0% |
| kperf · kplus vs kpool | Autocommit | 50% | 134773 | -1.7% | +3.0% | +7.0% |
| kperf · kplus vs kpool | Pipeline of 120 | 10% | 7591 | -5.4% | +6.3% | +29.4% |
| kperf · kplus vs kpool | Pipeline of 120 | 50% | 134773 | -3.4% | +24.8% | +50.6% |

The -bounds.csv files give assignments attaining both limits. Differences below 1% on this machine are sensitive to noise even when every assignment has the same sign.

### Does one history drive the gain?

Here I fix the local share of key 7 and change the weights of the histories. Savings and the range after dropping one history are in µs. The last column is the smallest share of calls I need to move to reach a tie. A dash means all differences have the same strict sign. This calculation holds the measured medians fixed.

| Stage | Comparison | Mode | Key 7 | Saved | Drop one history | Move to tie |
|---|---|---|---:|---:|---:|---:|
| kwirelimit | kcache vs native | Autocommit | 100% | -6.530 | -7.375 … -5.337 | — |
| kperf | kplus vs kpool | Autocommit | 10% | -0.383 | -0.809 … 0.033 | 4.14% |
| kperf | kplus within session | Autocommit | 10% | -0.035 | -0.437 … 0.219 | 0.49% |
| kperf | kplus vs kpool | Autocommit | 100% | 6.847 | 3.837 … 7.941 | 22.72% |
| kperf | kplus within session | Autocommit | 100% | 8.188 | 5.547 … 9.109 | 36.76% |
| kperf | kplus vs kpool | Pipeline of 120 | 10% | 0.641 | 0.385 … 0.788 | 15.95% |
| kperf | kplus within session | Pipeline of 120 | 10% | 0.761 | 0.477 … 0.881 | 22.87% |
| kperf | kplus vs kpool | Pipeline of 120 | 100% | 10.086 | 7.387 … 11.266 | 36.96% |
| kperf | kplus within session | Pipeline of 120 | 100% | 10.073 | 7.276 … 11.209 | 38.39% |

Both arms of the paired kplus test use the same allocator. The -weights.csv files give the assignments at equality. See [the calculation](decision.md). Each history keeps the same cost as its weight changes.

### How long does a statement live? khorizon

I chose eight kperf histories before the run and used four rounds. Each test opens a fresh session with no statement warm-up. It uses one key throughout. The total includes PQprepare, all calls with result checks and DEALLOCATE ALL. The last column also charges for connection. Control queries and disconnect are outside the timer. Plans use auto and the data are warm.

Times are per call. Generic counts are the observed mean for kplus per statement lifetime. On all 12,288 connections the first five calls, or fewer for a shorter run, used custom plans without the dispatcher. All later calls used generic plans. Autocommit waits for each reply. A pipeline sends the entire sequence before reading replies, including the cost of BEGIN and COMMIT.

| Mode | Key | Calls | Generic | PG | kcache | kpool | kplus | Saving vs PG | With connection |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Autocommit | 7 | 1 | 0.0 | 714.33 | 689.86 | 714.73 | 693.80 | +2.9% | +4.5% |
| Autocommit | 7 | 5 | 0.0 | 278.71 | 270.80 | 262.71 | 260.35 | +6.6% | +3.7% |
| Autocommit | 7 | 6 | 1.0 | 255.67 | 264.59 | 242.00 | 249.79 | +2.3% | +1.7% |
| Autocommit | 7 | 16 | 11.0 | 183.19 | 181.75 | 167.78 | 168.94 | +7.8% | +6.0% |
| Autocommit | 7 | 64 | 59.0 | 140.62 | 141.61 | 132.96 | 128.64 | +8.5% | +8.0% |
| Autocommit | 7 | 256 | 251.0 | 124.97 | 130.32 | 123.21 | 118.71 | +5.0% | +4.8% |
| Autocommit | 8 | 1 | 0.0 | 673.96 | 671.87 | 667.51 | 673.20 | +0.1% | +1.6% |
| Autocommit | 8 | 5 | 0.0 | 247.86 | 253.87 | 238.18 | 234.20 | +5.5% | +3.6% |
| Autocommit | 8 | 6 | 1.0 | 234.44 | 235.61 | 221.93 | 225.44 | +3.8% | +2.3% |
| Autocommit | 8 | 16 | 11.0 | 158.74 | 161.27 | 144.31 | 144.68 | +8.9% | +6.9% |
| Autocommit | 8 | 64 | 59.0 | 116.33 | 116.83 | 109.34 | 111.08 | +4.5% | +4.6% |
| Autocommit | 8 | 256 | 251.0 | 101.90 | 103.18 | 100.05 | 101.36 | +0.5% | +0.5% |
| Pipeline | 7 | 1 | 0.0 | 863.52 | 850.83 | 852.88 | 857.34 | +0.7% | +1.7% |
| Pipeline | 7 | 5 | 0.0 | 206.44 | 209.73 | 205.71 | 205.24 | +0.6% | +0.2% |
| Pipeline | 7 | 6 | 1.0 | 175.26 | 186.24 | 169.95 | 180.30 | -2.9% | -0.2% |
| Pipeline | 7 | 16 | 11.0 | 85.14 | 84.09 | 81.51 | 79.50 | +6.6% | +3.5% |
| Pipeline | 7 | 64 | 59.0 | 42.51 | 37.70 | 42.27 | 34.06 | +19.9% | +15.4% |
| Pipeline | 7 | 256 | 251.0 | 31.85 | 26.83 | 31.38 | 23.05 | +27.6% | +23.8% |
| Pipeline | 8 | 1 | 0.0 | 849.12 | 831.59 | 810.21 | 837.11 | +1.4% | +0.8% |
| Pipeline | 8 | 5 | 0.0 | 186.16 | 182.72 | 177.22 | 176.68 | +5.1% | +3.1% |
| Pipeline | 8 | 6 | 1.0 | 155.90 | 160.17 | 149.65 | 152.75 | +2.0% | +0.1% |
| Pipeline | 8 | 16 | 11.0 | 62.64 | 63.66 | 58.94 | 59.44 | +5.1% | +1.3% |
| Pipeline | 8 | 64 | 59.0 | 20.85 | 20.89 | 19.10 | 19.68 | +5.6% | +5.1% |
| Pipeline | 8 | 256 | 251.0 | 9.96 | 10.37 | 9.29 | 9.56 | +3.9% | +2.0% |

### Selection in a new session, khorizon

Both builds reuse batch storage. I compare kplus with kpool on key 7 including preparation and DEALLOCATE ALL. The last two columns add PQconnectdb. The intervals resample paired rounds on the same eight histories.

| Mode | Calls | Saving | Interval | With connection | Interval with connection |
|---|---:|---:|---:|---:|---:|
| Autocommit | 1 | +2.9% | -3.3% … +5.8% | +1.1% | -4.8% … +4.5% |
| Autocommit | 5 | +0.9% | -3.2% … +4.9% | -0.6% | -5.4% … +3.3% |
| Autocommit | 6 | -3.2% | -7.3% … -0.3% | -2.3% | -7.1% … -0.4% |
| Autocommit | 16 | -0.7% | -3.2% … +1.7% | -1.2% | -4.3% … +1.4% |
| Autocommit | 64 | +3.2% | +1.9% … +5.4% | +2.6% | +0.9% … +4.7% |
| Autocommit | 256 | +3.7% | +2.5% … +6.2% | +3.6% | +2.4% … +6.0% |
| Pipeline | 1 | -0.5% | -5.9% … +3.7% | +0.5% | -4.2% … +2.9% |
| Pipeline | 5 | +0.2% | -6.2% … +4.9% | -0.1% | -5.8% … +4.2% |
| Pipeline | 6 | -6.1% | -8.8% … -2.9% | -2.0% | -6.8% … +0.5% |
| Pipeline | 16 | +2.5% | -4.5% … +6.0% | +0.6% | -5.6% … +3.7% |
| Pipeline | 64 | +19.4% | +15.0% … +23.7% | +14.2% | +9.6% … +19.1% |
| Pipeline | 256 | +26.5% | +21.1% … +32.9% | +22.9% | +18.1% … +29.1% |

At six calls I paid for a generic plan and used it once. Excluding connection, selection slowed autocommit by 3.22% and the pipeline by 6.09%. Both intervals crossed zero at 16 calls. At 64 and 256 both stayed positive even including connection. For 256 calls on control key 8, both means were negative with connection and both intervals included zero.

I did not measure the exact crossing. See khorizon-summary.csv for phase costs and 1,200 paired resamples. Small differences and reversals between neighbouring points leave the order open.

## 10. Earlier examples

In t002844, releasing the old transaction before the earlier read reduced the next U batch from 1,200 candidates to one. Dead items covered 1,199 TIDs. Releasing it later left all 1,200. In the first case both builds used three accesses. In the second the dispatcher reduced 22 to 10. I inspected the pages separately.

In matched and fanout, U had the same 968 TIDs on key 7. V had 2 and 500 candidates respectively. First reads took 11 and 23 accesses against 18 for PostgreSQL. Declining the second switch kept U and cost five extra accesses.

In kverify, adding V matches returned execution to U. I tried local writes and a commit in a second session. On stable data I reused V up to seven times. I checked missing rows, NULL and a different version. The cache keeps a choice. PostgreSQL still reads and checks each row.

The assertion builds passed the PostgreSQL core tests. core.tap — 243 of 243, auto.tap — 243 of 243, limit.tap — 243 of 243, plus.tap — 243 of 243. I also ran 311 Workbench controls on the enabled code path. An early attempt to reduce wrapper work lost column names. I discarded it before timing comparisons and restored the top-level result description.

### Can counting rows change the index? kobserve and kheap

In kleaves I ran count(DISTINCT tenant) between two pageinspect readings. At 4,096 prefixes with stale statistics the number of LP_DEAD marks went from 0 to 21188. I checked the aggregate plan on fresh clusters and repeated it with a forced sequential scan. The main timer excludes the aggregate. The table counts marked V leaf items before and after the aggregate, then key checks on an uncapped probe.

| Case | Count plan | Before | After | Δ with Seq Scan | Checks without count | Checks after count |
|---|---|---:|---:|---:|---:|---:|
| d20k1 | Index Only Scan acct_ver | 0 | 7568 | 0 | 8 | 8 |
| decoy | Index Only Scan acct_ver | 0 | 21190 | 0 | 20427 | 20426 |
| e20k16 | Index Only Scan acct_ver | 0 | 21188 | 0 | 23 | 23 |
| f20k128 | Index Only Scan acct_ver | 0 | 21188 | 0 | 18679 | 18679 |
| g20k1024 | Index Only Scan acct_ver | 0 | 21188 | 0 | 19851 | 19851 |
| h20k4096 | Index Only Scan acct_ver | 0 | 21188 | 0 | 20058 | 20058 |
| i20kfresh | Seq Scan  | 0 | 0 | 0 | 0 | 0 |
| late | Index Only Scan acct_ver | 0 | 21189 | 0 | 20426 | 20425 |
| multiple | Index Only Scan acct_ver | 0 | 3187 | 0 | 67 | 67 |
| single | Index Only Scan acct_ver | 0 | 2080 | 0 | 16 | 16 |

Marks increased on 9 of ten histories. With a sequential scan all ten changes were zero. Repeat counts reproduced the kleaves marks in 10 cases. Compared with no prior count, the original count left 7 complete traces unchanged and the sequential scan left 9. I checked path, root accesses, starts, lateral moves, leaf order and key checks on separate clusters.

In late, all three cases had one visible match, first batches of 1,120 on U and one on V and a score of 70.08%. With no count or a sequential count, the uncapped scan found another V batch and stayed on U. After an index count it chose V. The four-step limit kept U in both maps. Each query returned one row. The diagnostic count could change the choice.

In single, the leaf and key counts and final V path agreed. Root hits fell from 26 to 18 after either count. V fell from 17 to 9. This also happened without new marks. The change in accesses alone cannot isolate LP_DEAD.

At 4,096 prefixes before counting I recorded 75 leaf visits and 20058 key checks without the cap, then 4 and 785 with it. After the aggregate, check counts were 20058 and 785. I use the map without the earlier count. Both traces and page numbers are in the archive.

### Which histories ran before?

I found 50 stages with 612 input files, 381 distinct SQL bodies and 326 different prefixes through the second control EXPLAIN. The prefix covers setup, updates and the control read. I compare bytes. Replacing a timer later in the script leaves the same history. Different SQL can still create similar physical states.

All kvalid, klimit and kfrontier prefixes first appeared in those stages. One kheld case ran in kwarm, two kproofset cases in kspot. All six kwireedge inputs deliberately repeat kfrontier. See input-overlap.csv.

Five kperf histories had run during error checks or an assertion-enabled client test. Seven first ran in kperf. I compare the added saving in µs from selection on two builds with the same storage. The groups differ in composition.

| Protocol | Key 7 | Seven new | Five previously used |
|---|---:|---:|---:|
| Autocommit | 10% | 0.976 | -2.286 |
| Autocommit | 100% | 11.401 | 0.471 |
| Pipeline of 120 | 10% | 1.026 | 0.102 |
| Pipeline of 120 | 100% | 14.691 | 3.638 |

## 11. Costs and limits

Across 50 stages the timers covered 26,367,712 calls including both arms, controls and diagnostic builds. The unit of repetition is a cluster for one workload. Calls in a block are dependent.

The archive holds 4717 Workbench records, one per cluster, including development, training, validation and diagnostics. Each series has its own comparison.

PostgreSQL 20devel 9a96fa1 and Workbench 165b9ed ran under QEMU with WHPX on Alpine Linux 3.22.8 x86-64, kernel 6.12.115, musl 1.2.5, six vCPUs and GCC 14.2 at -O1. Blocks were 8 KiB, shared_buffers 256 MiB and locale C. JIT, autovacuum and synchronous_commit were off. The initial server tests used three warmed blocks of 500 calls per key and separate blocks of 48 PREPARE, EXECUTE and DEALLOCATE cycles. They include SPI and result checks. Data and catalogs were warm. Hints can span several preparations in one transaction. Other allocators and client environments can change the results.

I take the median over clusters per history and then an equal-weight mean. Compare builds within each series. I tested the experimental code on the lab schema only.

Training spanned 357 s from first workload start to last finish, including cluster setup between workloads. Workbench SQL accounted for 70.013 s with 13.078 s inside timed blocks. I charge training separately from call latency.

### Calls to recover the cost of collecting examples

For 81 training histories SQL alone took 70.01 s. Summing cluster preparation through result collection gives 318.50 s before final shutdown. Divide each cost by the measured saving for a fixed mix. This compares elapsed lab time with cumulative query time. Their economic value can differ. Development, maintenance and retraining are outside the calculation.

| Condition | Saved, µs | SQL only, million calls | With setup, million calls |
|---|---:|---:|---:|
| kvalid · Confidence, 100% key 7 | -0.044 | no payback | no payback |
| kvalid · Confidence, 50% key 7 | -0.213 | no payback | no payback |
| kvalid · Early veto, 100% key 7 | 1.449 | 48.32 | 219.82 |
| kvalid · Early veto, 50% key 7 | 0.545 | 128.35 | 583.88 |
| kheld · kfast against PostgreSQL, 100% key 7 | 3.691 | 18.97 | 86.28 |
| kheld · kfast against Two thresholds, 100% key 7 | -0.441 | no payback | no payback |
| kfrontier · kline against PostgreSQL, 100% key 7 | 3.006 | 23.29 | 105.94 |
| kfrontier · kline against Thresholds and limit, 100% key 7 | 0.319 | 219.81 | 999.95 |
| kperf · selection with storage fixed, Autocommit, 10% key 7 | -0.383 | no payback | no payback |
| kperf · selection with storage fixed, Autocommit, 100% key 7 | 6.847 | 10.23 | 46.52 |
| kperf · selection with storage fixed, Pipeline of 120, 10% key 7 | 0.641 | 109.19 | 496.72 |
| kperf · selection with storage fixed, Pipeline of 120, 100% key 7 | 10.086 | 6.94 | 31.58 |

In kperf the kpool comparison holds batch reuse constant. Estimates near zero are especially sensitive to the mix and measurement noise. See section 9.

### Charging for training and fitting

The Workbench timestamps, rounded to seconds, span about 357 s. I ran fit.py in nine fresh Python 3.10.11 processes on the Windows host. Including startup, checking 324 records, fitting and writing both model files, the median was 0.118 s, ranging from 0.099 to 0.129 s. All files matched byte for byte. Including that local refit gives a one-time cost of about 357.1 s. This already includes the SQL runs.

I also timed linear.py with model.json available. All nine runs produced identical files, with a median of 45.8 ms. Only kline pays this extra charge in payback.csv.

| Condition | Saved per call, µs | Interval | To recover, M calls | Net at 100M, s |
|---|---:|---:|---:|---:|
| SPI · confidence | -0.044 | -4.4% … +1.8% | no payback | -361.5 |
| SPI · early veto | 1.449 | +3.5% … +8.7% | 246.5 | -212.2 |
| Autocommit · selection with storage fixed · 10% | -0.383 | -1.3% … +0.5% | no payback | -395.4 |
| Autocommit · selection with storage fixed · 100% | 6.847 | +4.1% … +6.7% | 52.2 (43.3 … 71.9) | 327.6 |
| Pipeline of 120 · selection with storage fixed · 10% | 0.641 | +3.6% … +8.8% | 557.0 (391.1 … 996.5) | -293.0 |
| Pipeline of 120 · selection with storage fixed · 100% | 10.086 | +29.7% … +35.2% | 35.4 (32.4 … 39.6) | 651.4 |
| Autocommit · 64 calls per connection · same storage, including connection | 3.773 | +0.9% … +4.7% | 94.7 (51.5 … 276.2) | 20.1 |
| Autocommit · 256 calls per connection · same storage, including connection | 4.522 | +2.4% … +6.0% | 79.0 (45.9 … 119.1) | 95.1 |
| Pipeline · 64 calls per connection · same storage, including connection | 8.137 | +9.6% … +19.1% | 43.9 (31.2 … 66.7) | 456.6 |
| Pipeline · 256 calls per connection · same storage, including connection | 8.208 | +18.1% … +29.1% | 43.5 (32.0 … 55.9) | 463.7 |

Multiply millions of calls by µs saved, then subtract the one-time cost in seconds. Positive means time saved. Parentheses use the absolute savings interval for kperf and khorizon when both ends are positive. If the interval includes zero, finite payback is uncertain. I hold the lab costs fixed and exclude hardware, compilation, maintenance and distribution changes. See payback.csv for paired estimates and short connections.

### Which build would I keep for the whole run?

Choose one of four builds given a protocol, call count and overall share of key 7. Each of the 12 histories has equal weight and a local share of 0, 10, 50 or 100%. Charge kcache and kplus once for training and fitting. Exclude development, compiling and connection setup as in kperf.

For each assignment I compare with the fastest single build in hindsight. Regret is the extra µs per call. I minimize the largest regret over all assignments. The last column gives the volume at which this choice changes from kpool to kplus on the measured grid. It ignores timing noise.

| Mode | Key 7 | Assignments | At 100M | Worst regret | Worst difference vs PG | Switch to kplus, M |
|---|---:|---:|---|---:|---:|---:|
| Autocommit | 0% | 1 | kpool | 0.000 | -0.370 | none |
| Autocommit | 10% | 7591 | kpool | 0.446 | 0.446 | 582.3 |
| Autocommit | 50% | 134773 | kpool | 4.223 | 0.525 | 119.1 |
| Autocommit | 100% | 1 | kplus | 0.000 | -5.223 | 52.2 |
| Sequential, 120 per transaction | 0% | 1 | kpool | 0.000 | -0.004 | none |
| Sequential, 120 per transaction | 10% | 7591 | kpool | 0.443 | 0.443 | 440.1 |
| Sequential, 120 per transaction | 50% | 134773 | kpool | 4.641 | 0.103 | 102.9 |
| Sequential, 120 per transaction | 100% | 1 | kplus | 0.000 | -6.704 | 46.9 |
| Pipeline of 8 | 0% | 1 | kpool | 0.000 | -0.018 | none |
| Pipeline of 8 | 10% | 7591 | kpool | 0.218 | 0.218 | 245.9 |
| Pipeline of 8 | 50% | 134773 | kplus | 4.184 | 3.917 | 76.9 |
| Pipeline of 8 | 100% | 1 | kplus | 0.000 | -7.324 | 37.9 |
| Pipeline of 120 | 0% | 1 | kpool | 0.000 | -0.145 | none |
| Pipeline of 120 | 10% | 7591 | kpool | 0.218 | 0.218 | 245.2 |
| Pipeline of 120 | 50% | 134773 | kplus | 4.165 | 3.622 | 72.3 |
| Pipeline of 120 | 100% | 1 | kplus | 0.000 | -7.412 | 35.4 |

A positive worst difference means the chosen build can lose to PostgreSQL. At 10% key 7 in autocommit with equal local shares, selection loses to kpool on average even with training paid. With just the overall share known, kplus reduces worst regret over very long runs. Minimizing regret allows regressions.

See deployment-pairs.csv, deployment.csv and deployment-bands.csv for differences, worst assignments and fee boundaries. [The method](decision.md) includes an enumeration check on small grids. The comparison fixes history costs, weights and the selected build throughout, without retraining.

## 12. Sources

I borrowed the fallback idea from [Kepler](https://arxiv.org/abs/2306.06798) and [Google’s implementation](https://github.com/google/kepler). I used a table of paired outcomes here. I checked [btgetbatch](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtree.c), [pageinspect](https://www.postgresql.org/docs/current/pageinspect.html), [pgstattuple](https://www.postgresql.org/docs/current/pgstattuple.html) and [amcheck](https://www.postgresql.org/docs/current/amcheck.html).

For allocation and client work see [batchscan.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/index/batchscan.c), [slab.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/mmgr/slab.c), [pg_backend_memory_contexts](https://www.postgresql.org/docs/current/view-pg-backend-memory-contexts.html) and [libpq pipelines](https://www.postgresql.org/docs/current/libpq-pipeline-mode.html). See also [related work](references.md) and [previous experiments](continuity.md).
