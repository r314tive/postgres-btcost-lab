# Which rule should open the other index?

The previous client test compared the confidence rule with the PostgreSQL
plan. Both could reuse the memory for a B-tree batch. I had no corresponding
measurement for the two simpler thresholds or the fitted time estimate.

## Before the run

Keep the allocator, query, early rejection by statistics, four-step probe
limit and four transaction-local hints the same. Change only the two
functions that decide whether to probe V and whether to accept it.

| Build | When to try V and when to keep it |
| --- | --- |
| native | Unmodified PostgreSQL |
| kpool | PostgreSQL's plan with the batch allocator |
| kfixed | At least 384 TIDs in U and 1 to 128 in V |
| kplus | The previous Wilson table, with a cutoff of 60% |
| klinear | Positive estimated saving after the previous calibration |

The last three use the same allocator. All three still have to check that
there is no second batch. The fixed rule has no fitted parameters. The
other two keep the estimates from the earlier training runs. No fitting
on these queries.

The primary comparison is kplus against kfixed for key 7 in autocommit
after warm-up. Also compare both with klinear, kpool and native. Report
the largest slowdown in one history and the number of cases at least 5%
slower. A difference of less than 1% in the mean is too small to choose
a rule on this machine. If the interval for the difference includes
zero, leave the order open.

## Workload

[inputs.json](inputs.json) fixes the SQL digests, seeds and cases. The
first 24 histories vary the number of updates to one code and the number
of other rows with version 7. Six more cover a different updated code,
a short history, frequent values before and after ANALYZE, a change to
the leading key and a sparse index. Each history has the same weight.
These inputs were chosen to distinguish the rules. They give no estimate
of how often such cases occur elsewhere.

Run the 24 earlier functional checks on both new builds. For timing, use
three independently shuffled orders and the reverse of each. Each entry
in an order gets a fresh Workbench cluster. The client runs both prepared
statements on the same connection in the order AB BA BA AB. A uses the
built-in plan. B may choose a second index. Both statements use the same
allocator on each build. Check the returned values including the control
key. Each block contains 120 calls. The timer for a transaction includes
BEGIN and COMMIT. Pipeline figures are time per call over the whole block.

Average the four B blocks for a condition, take the median over six
clusters per history, then average the 30 medians. Compute percentage
savings from those means. Resample whole forward/reverse pairs within a
history, keeping all builds together. Keep the histories fixed. Compare
this with the change between A and B on each build. The current rule can
lose time even when execution returns to the original path.

For the ten histories listed under `short`, repeat with a fresh connection,
one key per run and the six lifetimes in [horizon.c](../confidence/horizon.c).
Use two shuffled orders and their reverses. Report the cost including
connection, preparation, calls and deallocation. Compare the operating
cost of each trained rule with kfixed before charging the previous
one-time cost of training.
