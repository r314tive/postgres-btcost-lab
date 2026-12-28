# When would I try V?

I gave each training history one vote. I averaged two Workbench runs
per build. A win meant a saving of more than 5% over the original
PostgreSQL path on key 7, after paying for both U and V. I kept key 8
out of training.

For n histories and win fraction p in one cell I used the lower end
of the Wilson interval.

```text
L = (p + z²/(2n) − z sqrt(p(1−p)/n + z²/(4n²))) / (1 + z²/n)
z = 1.959963984540054
```

The score is `floor(10000 L)`, or zero below eight histories. I permit V
at 6000 or above. This is a rule fitted to a synthetic grid. It cannot
promise a 60% success rate on a live server. If no cell in the row
qualifies I skip V entirely. After a failed check of V I resume U.
The time spent on V still counts.

## Timing

For a prepared plan I average three blocks of 500 calls per key and
cluster. The preparation test uses blocks of 48 PREPARE, EXECUTE and
DEALLOCATE cycles with warm catalogs. Each build checks the same
values. The server timer includes PL/pgSQL, SPI and the decision.
Network, loading and training are outside it. I use EXPLAIN to check
the plan.

I take the median of cluster means for each key. I average costs across
histories before computing percentage savings. The summary.json
intervals resample paired rounds within each fixed history. Orders are
mirrored. Runs in one VM need not be independent. The intervals cover
neither new workloads nor other hardware.

In kold I treat first reads separately. Changes in visibility and
LP_DEAD can affect the next read.

## Checks

- kcounter tries both batches on the same SQL independently of the
  classifier. I count missed gains against that series' own clean
  control. With one U TID the pilot skips V, so its cost is unknown.
- ktx keeps a prepared statement in one session and commits every
  1, 4 or 16 calls out of 192. The timer includes COMMIT, the loop and
  the result check. Another session holds an uncommitted update.
  The set of histories varies by series.
- In mix.csv let a be the saving for the first cycle and b the saving
  per warmed call. Estimated savings over N calls are
  `a + (N − 1)b`. Cache transitions can invalidate this approximation.
  I did not use this threshold for training.
