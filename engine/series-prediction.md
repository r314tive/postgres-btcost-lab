# Repeated hot key, registered before measuring the series

In released-analyze, compare project with bridge for the first 16 executions on key 7. Use a single prepared statement per load and two mirrored rounds, with a new cluster each time. Count the first query. Do not mix in key 8 or the forced probes.

For n visits predict cumulative bridge minus project root buffer accesses using the first-key difference from initial and assuming all later visits pay the warmed difference from matrix/bridge.

| Case | Prediction | First tie | First strict win |
|---|---|---:|---:|
| t002808 | 14 − 2(n − 1) | 8 | 9 |
| t002827 | 1 − (n − 1) | 2 | 3 |
| t002844 | 14 − 2(n − 1) | 8 | 9 |

The original warmed observations include other keys and forced probes. Reject the prediction for a case if any prefix differs in either round. This tests a conditional model of repeat visits, without relaxing the first-visit safety rule.
