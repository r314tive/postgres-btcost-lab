# Release timing challenge to seen

The same-key observation on t002844 appeared useful. Can one earlier U probe on key 7 produce a misleading discount when a transaction still held old versions during that probe?

Use t002808, t002844 and the control t002854. Keep the horizon pinned through ANALYZE and sample the catalog. Release bt_hold either just before the earlier single-key lookup (pinned-before), or just after it (pinned-after). Both treatments commit the earlier lookup and release the horizon before preparing the target query. Assert the pin counts at both boundaries. Compare seen and project in two mirrored rounds, including the cost of the prior lookup.

Prediction on t002844 if the pending counters survive commit and change the plan in both treatments: U is cheap after release-before and expensive after release-after. A regression in either treatment disqualifies seen. No plan change is inconclusive about the hazard. The test does not observe the counters or page flags directly. This is a targeted falsification after development, separate from the frozen sample.
