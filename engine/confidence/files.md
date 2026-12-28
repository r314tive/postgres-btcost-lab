# Reading the experiment

All tables below are in [tables/](tables/). The [archive](runs.tar.gz)
contains the SQL and receipts. See the [commands](README.md#check-the-numbers)
to recalculate them.

## Builds

| Build | Change |
| --- | --- |
| native | Unmodified PostgreSQL |
| kstock | Extra planning and a CustomScan that always uses the original child |
| khint | Earlier first-batch rule with a 1% ver frequency threshold |
| kpilot | With several U TIDs, open V and use its first batch |
| kgate | Require a 60% lower score or resume U |
| kloose | Same at 10% |
| kguard | Check prefix count and frequent values before switching |
| kmemory | Temporarily skip an unsuccessful probe |
| klease | Also reuse a strong positive decision up to seven times |
| kproof | Check V for another batch and remember refusals after probing |
| kfast | Same choices, retain wrapper column names and pass through the child slot |
| ksimple | Same code, try U ≥ 384 and V from 1 to 128 before checking continuation |
| kauto | As kfast, including generic plans chosen in auto mode without bound values at plan time |
| kbound | As kauto, limit exploratory work on V to four B-tree steps |
| kcache | Limit V and keep four positive transaction-local slots |
| kmap, kmapcap | Trace leaf visits without and with the limit. Excluded from the timing comparisons |
| ksmall | Four slots and a cap with the ksimple thresholds |
| kline | Four slots and a cap with a calibrated estimate of time saved |
| kpool | Reuse free space for batches with the original plan |
| kplus | Storage change with kcache selection |
| kassert, kautoassert, kcacheassert, kplusassert | Assertion builds of kproof, kauto, kcache and kplus |

## Files

| Question | Files |
| --- | --- |
| What ran and how much was timed? | runs.csv, experiment_time.csv, binaries.json, timed-calls.csv. The bench_blocks_seconds field covers the main SPI blocks only |
| Did the controls pass? | checks.json and the TAP logs. The original 19 SQL controls grew to 24 |
| What was reused? | input-overlap.csv, first-use.csv. Prefixes stop before timer replacement. Seven kperf histories had no earlier run including error tests |
| What happened on earlier examples? | kold.csv, kaudit.json and kpages.json for pageinspect and pgstatindex |
| What did the first scan see? | pristine-leaves.json before diagnostic queries, leaves.json and leaves.csv for order, page numbers and key checks |
| Did inspection change the data? | observation-effect.csv and inspections.csv for LP_DEAD after an aggregate |
| Did the decision change? | transitions.json for individual calls, files ending in -routes.csv for both index counters per block |
| What did the rule miss? | counterfactual.csv, frontier-candidates.csv and frontier-decisions.csv. These use measured V time including both probes |
| What was the extra observation worth? | value.json and witness.json for the equal first batches |
| How did repeated calls behave? | latency.csv, summary.json, mix.csv, transactions.csv, stream.csv and cross.csv for alternating prepared statements |
| Did the result reach the client? | kwire.csv, kwire-plans.csv, kmixed.csv, transfer.csv and transfer-summary.csv for SPI, forced generic and auto |
| Which part of the call changed? | kdiff.csv and kdiff-summary.csv for the client and four execution phases, backend CPU, voluntary switches and index counts |
| What changed with storage? | kmechanism.csv, kperf-summary.csv, kperf-paths.csv, kperf-plans.csv, kpoolerror.csv |
| How large was the interaction? | kperf-effects.csv, kperf-contrasts.csv and kperf-contrasts-by-case.csv, including AB and BA with A/A controls |
| How much does the mix matter? | kstream-mix.json, kmixed-mix.json, -weights.csv for frequencies and -bounds.csv for attainable limits |
| What about a new connection? | khorizon-summary.csv for 1 to 256 calls |
| What if training is charged? | payback.csv, training-cost.json, deployment.csv, deployment-pairs.csv and deployment-bands.csv |

The training labels are in training-stability.json. Nine isolated runs
of fit.py and linear.py are in [training-fit.json](training-fit.json)
and [linear-fit.json](linear-fit.json). For new timings use
[training_fee.py](training_fee.py) with a directory containing unpacked
results and sql plus a new output file. [linear_fee.py](linear_fee.py)
also needs a new filename. Rechecking the tables uses the saved timings.
