# Signal tests on PostgreSQL B-tree batches

614 Workbench loads and 4238 recorded plans. 434 instrumented observations checked against the project build. 0 root shared reads.

## Decisions against project

A win means fewer root buffer hits plus reads on one automatic query. Each repeat counts once. The B totals include the prior lookup once where present. The last two rows reuse archived controls with identical SQL and the same project binary. Some cases recur in multiple stages. Compare only within a row.

| Stage / variant | Wins | Ties | Losses | Worst ΔB | Project B | Candidate B |
|---|---:|---:|---:|---:|---:|---:|
| dev/pulse | 16 | 4 | 4 | 23 | 632 | 652 |
| dev/seen | 12 | 8 | 4 | 23 | 632 | 672 |
| refine/guard | 4 | 20 | 0 | 0 | 632 | 618 |
| controls/guard | 2 | 78 | 0 | 0 | 1762 | 1755 |
| hold/guard | 6 | 58 | 0 | 0 | 1403 | 1382 |
| hold/pulse | 20 | 38 | 6 | 24 | 1403 | 1388 |
| collision/proxy | 6 | 18 | 4 | 28 | 664 | 737 |
| collision/guard | 2 | 26 | 0 | 0 | 664 | 657 |
| reinsert/guard | 6 | 0 | 2 | 12 | 148 | 150 |
| reinsert/proxy | 6 | 0 | 2 | 12 | 148 | 150 |
| repair/compact | 4 | 28 | 0 | 0 | 780 | 766 |
| fresh/compact | 10 | 38 | 0 | 0 | 876 | 841 |
| confirm/compact | 2 | 78 | 0 | 0 | 1762 | 1755 |
| stretch/compact | 2 | 90 | 0 | 0 | 2067 | 2060 |

Guard passes all gates — False. Compact passes all gates — True.

## Direct observations of the earlier U lookup

In the collision stage the pending index count includes planning activity. Marked counts new line pointer hints. Covered counts TIDs represented by those hints. Later heap block visits use the diagnostic forced U after the two automatic probes on project. They depend on the preceding queries.

| Case | Arm | U blocks | Leaves | TIDs | Heap visits | Marked | Covered | Later heap |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| h11 | released-include-generic | 60 | 29 | 2637 | 40 | 2636 | 2636 | 1 |
| h11 | released-plain-generic | 8 | 3 | 2637 | 40 | 59 | 2636 | 1 |
| t002844 | pinned-after | 3 | 1 | 1200 | 19 | 0 | 0 | 19 |
| t002844 | pinned-before | 4 | 1 | 1200 | 19 | 6 | 1199 | 1 |
| t002844 | released-alias | 4 | 1 | 1200 | 19 | 7 | 1199 | 19 |
| t002844 | released-same | 4 | 1 | 1200 | 19 | 6 | 1199 | 1 |
| u1349 | pinned-after | 4 | 2 | 1350 | 21 | 0 | 0 | 21 |
| u1349 | pinned-before | 6 | 2 | 1350 | 21 | 13 | 1349 | 1 |
| u1537 | pinned-after | 4 | 2 | 1538 | 24 | 0 | 0 | 24 |
| u1537 | pinned-before | 6 | 2 | 1538 | 24 | 33 | 1537 | 1 |
| u1823 | pinned-after | 4 | 2 | 1824 | 28 | 0 | 0 | 28 |
| u1823 | pinned-before | 6 | 2 | 1824 | 28 | 53 | 1823 | 1 |
| u2027 | pinned-after | 4 | 2 | 2028 | 31 | 0 | 0 | 31 |
| u2027 | pinned-before | 6 | 2 | 2028 | 31 | 23 | 2027 | 1 |

## Workbench timing

Microseconds per call, 16 pairs of fresh clusters per comparison. Negative differences favor the candidate. Differences and percentages use paired medians. Intervals use median order statistics under an independence assumption. See the [protocol](timing-protocol.md) for what the timed loops include.

| Variant | Loop | Project | Candidate | Paired Δ | Median Δ % | 95% interval for Δ |
|---|---|---:|---:|---:|---:|---:|
| pulse | plan | 16.4956 | 16.6754 | +0.0384 | +0.23% | [-0.1633, +1.4170] |
| pulse | publish | 2.0574 | 2.0370 | -0.0025 | -0.12% | [-0.0577, +0.0743] |
| pulse | clean | 1.7745 | 1.7402 | -0.0295 | -1.68% | [-0.0605, -0.0035] |
| proxy | plan | 16.4956 | 16.6210 | +0.3070 | +1.88% | [-0.1267, +0.5975] |
| proxy | publish | 2.0574 | 2.0876 | +0.0301 | +1.48% | [-0.0912, +0.0591] |
| proxy | clean | 1.7745 | 1.7693 | +0.0131 | +0.75% | [-0.0108, +0.0557] |
| guard | plan | 16.4956 | 16.5255 | +0.2076 | +1.26% | [-0.1677, +0.8222] |
| guard | publish | 2.0574 | 1.9951 | -0.0601 | -2.91% | [-0.1595, -0.0014] |
| guard | clean | 1.7745 | 1.7347 | -0.0322 | -1.86% | [-0.0793, -0.0172] |
| seen | plan | 16.4956 | 16.9139 | +0.4339 | +2.70% | [-0.0575, +1.9710] |
| seen | publish | 2.0574 | 2.0261 | -0.0172 | -0.83% | [-0.1914, -0.0032] |
| seen | clean | 1.7745 | 1.7511 | -0.0061 | -0.35% | [-0.0400, +0.0164] |
| compact | plan | 16.4956 | 16.5885 | +0.1253 | +0.76% | [-0.5188, +1.1103] |
| compact | publish | 2.0574 | 2.0092 | -0.0478 | -2.31% | [-0.1838, -0.0103] |
| compact | clean | 1.7745 | 1.7442 | -0.0307 | -1.71% | [-0.0561, -0.0036] |
