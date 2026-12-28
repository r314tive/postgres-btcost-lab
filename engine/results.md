# Paired decisions

846 fresh clusters, 5600 recorded plans, 0 root shared reads. Each plan is counted once.

- **bridge** — reject. Failing comparisons — initial/bridge, newfirst/bridge.
- **seen** — reject. Failing comparisons — newprior7/seen, horizon/seen, cross/seen.

## Automatic paths against project

Each key and repeat contributes one observation. Lower B wins. Totals are project → candidate. Both totals include both keys. The last column also charges each recorded prior once. Suppressed warm-ups and later forced paths are excluded. Compare only within a row.

| Stage / candidate | Win | Tie | Loss | Changed paths | ΔB range | Probe B | With prior B |
|---|---:|---:|---:|---:|---:|---:|---:|
| bridge/bridge | 12 | 68 | 0 | 12 | -2…0 | 418 → 398 | 418 → 398 |
| initial/bridge | 3 | 34 | 3 | 6 | -3…14 | 250 → 271 | 250 → 271 |
| prior7/seen | 2 | 38 | 0 | 2 | -5…0 | 245 → 238 | 1512 → 1505 |
| prior8/seen | 0 | 40 | 0 | 0 | 0…0 | 246 → 246 | 319 → 319 |
| newfirst/bridge | 4 | 88 | 4 | 8 | -3…14 | 539 → 565 | 539 → 565 |
| newfirst/seen | 0 | 96 | 0 | 0 | 0…0 | 539 → 539 | 539 → 539 |
| newsteady/bridge | 8 | 88 | 0 | 8 | -2…0 | 418 → 406 | 418 → 406 |
| newprior7/seen | 9 | 78 | 9 | 12 | -5…23 | 520 → 544 | 1605 → 1629 |
| newprior8/seen | 0 | 96 | 0 | 0 | 0…0 | 528 → 528 | 696 → 696 |
| horizon/seen | 6 | 16 | 2 | 8 | -5…14 | 162 → 170 | 1810 → 1818 |
| cross/seen | 28 | 0 | 20 | 36 | -5…23 | 312 → 392 | 1296 → 1376 |

## Prefix test on key 7

A tie or win refers to cumulative B, including the first execution. The prediction must match all 16 prefixes in both rounds for a case to pass.

| Case | Round | First tie | First strict win | ΔB at 16 | All prefixes match |
|---|---:|---:|---:|---:|---|
| t002808 | 1 | 8 | 9 | -16 | True |
| t002808 | 2 | 8 | 9 | -16 | True |
| t002827 | 1 | 2 | 3 | -14 | True |
| t002827 | 2 | 2 | 3 | -14 | True |
| t002844 | 1 | 8 | 9 | -16 | True |
| t002844 | 2 | 8 | 9 | -16 | True |

## Changed automatic paths or counts

Hot denotes key 7. Cold denotes key 8 and runs second. U uses acct_u, V uses acct_ver, S is sequential, B before a letter means bitmap. Each entry gives the root B and path.

| Test | Case | Arm | Round | Prior B | Hot | Cold |
|---|---|---|---:|---:|---|---|
| bridge/bridge | t002808 | released-analyze | 1 | 0 → 0 | 5V → 3U | 5V → 3U |
| bridge/bridge | t002808 | released-analyze | 2 | 0 → 0 | 5V → 3U | 5V → 3U |
| bridge/bridge | t002827 | released-analyze | 1 | 0 → 0 | 5V → 4U | 5V → 4U |
| bridge/bridge | t002827 | released-analyze | 2 | 0 → 0 | 5V → 4U | 5V → 4U |
| bridge/bridge | t002844 | released-analyze | 1 | 0 → 0 | 5V → 3U | 5V → 3U |
| bridge/bridge | t002844 | released-analyze | 2 | 0 → 0 | 5V → 3U | 5V → 3U |
| initial/bridge | t002808 | released-analyze | 1 | 0 → 0 | 8V → 22U | 6V → 3U |
| initial/bridge | t002827 | released-analyze | 1 | 0 → 0 | 8V → 9U | 6V → 4U |
| initial/bridge | t002844 | released-analyze | 1 | 0 → 0 | 8V → 22U | 6V → 3U |
| prior7/seen | t002844 | released-analyze | 1 | 22 → 22 | 8V → 3U | 5V → 3U |
| newfirst/bridge | h01 | released-analyze | 1 | 0 → 0 | 8V → 18U | 6V → 4U |
| newfirst/bridge | h04 | released-analyze | 1 | 0 → 0 | 8V → 11U | 6V → 3U |
| newfirst/bridge | h06 | released-analyze | 1 | 0 → 0 | 8V → 22U | 6V → 3U |
| newfirst/bridge | h09 | released-analyze | 1 | 0 → 0 | 8V → 17U | 6V → 4U |
| newsteady/bridge | h01 | released-analyze | 1 | 0 → 0 | 5V → 4U | 5V → 4U |
| newsteady/bridge | h04 | released-analyze | 1 | 0 → 0 | 5V → 3U | 5V → 3U |
| newsteady/bridge | h06 | released-analyze | 1 | 0 → 0 | 5V → 3U | 5V → 3U |
| newsteady/bridge | h09 | released-analyze | 1 | 0 → 0 | 5V → 4U | 5V → 4U |
| newprior7/seen | h01 | released-analyze | 1 | 18 → 18 | 8V → 4U | 5V → 8V |
| newprior7/seen | h02 | released-analyze | 1 | 55 → 55 | 8V → 18U | 5V → 8V |
| newprior7/seen | h04 | released-analyze | 1 | 11 → 11 | 8V → 3U | 5V → 3U |
| newprior7/seen | h05 | released-analyze | 1 | 38 → 38 | 8V → 13U | 5V → 8V |
| newprior7/seen | h06 | released-analyze | 1 | 22 → 22 | 8V → 3U | 5V → 8V |
| newprior7/seen | h07 | released-analyze | 1 | 33 → 33 | 8V → 4U | 5V → 3U |
| newprior7/seen | h09 | released-analyze | 1 | 17 → 17 | 8V → 4U | 5V → 8V |
| newprior7/seen | h10 | released-analyze | 1 | 27 → 27 | 8V → 4U | 5V → 8V |
| newprior7/seen | h11 | released-analyze | 1 | 99 → 99 | 8V → 31U | 5V → 3U |
| horizon/seen | t002808 | pinned-after | 1 | 21 → 21 | 8V → 8V | 6V → 6V |
| horizon/seen | t002808 | pinned-after | 2 | 21 → 21 | 8V → 8V | 6V → 6V |
| horizon/seen | t002808 | pinned-before | 1 | 22 → 22 | 8V → 8V | 5V → 5V |
| horizon/seen | t002808 | pinned-before | 2 | 22 → 22 | 8V → 8V | 5V → 5V |
| horizon/seen | t002844 | pinned-after | 1 | 21 → 21 | 8V → 22U | 6V → 3U |
| horizon/seen | t002844 | pinned-after | 2 | 21 → 21 | 8V → 22U | 6V → 3U |
| horizon/seen | t002844 | pinned-before | 1 | 22 → 22 | 8V → 3U | 5V → 3U |
| horizon/seen | t002844 | pinned-before | 2 | 22 → 22 | 8V → 3U | 5V → 3U |
| horizon/seen | t002854 | pinned-after | 1 | 304 → 304 | 8BV → 8BV | 6BV → 6BV |
| horizon/seen | t002854 | pinned-after | 2 | 304 → 304 | 8BV → 8BV | 6BV → 6BV |
| horizon/seen | t002854 | pinned-before | 1 | 434 → 434 | 8BV → 8BV | 5BV → 5BV |
| horizon/seen | t002854 | pinned-before | 2 | 434 → 434 | 8BV → 8BV | 5BV → 5BV |
| cross/seen | h04 | released-include-custom | 1 | 19 → 19 | 8V → 7U | 5V → 8V |
| cross/seen | h04 | released-include-custom | 2 | 19 → 19 | 8V → 7U | 5V → 8V |
| cross/seen | h04 | released-include-generic | 1 | 19 → 19 | 8V → 7U | 5V → 3U |
| cross/seen | h04 | released-include-generic | 2 | 19 → 19 | 8V → 7U | 5V → 3U |
| cross/seen | h04 | released-plain-custom | 1 | 11 → 11 | 8V → 3U | 5V → 8V |
| cross/seen | h04 | released-plain-custom | 2 | 11 → 11 | 8V → 3U | 5V → 8V |
| cross/seen | h04 | released-plain-generic | 1 | 11 → 11 | 8V → 3U | 5V → 3U |
| cross/seen | h04 | released-plain-generic | 2 | 11 → 11 | 8V → 3U | 5V → 3U |
| cross/seen | h06 | released-include-custom | 1 | 48 → 48 | 8V → 16U | 5V → 8V |
| cross/seen | h06 | released-include-custom | 2 | 48 → 48 | 8V → 16U | 5V → 8V |
| cross/seen | h06 | released-include-generic | 1 | 48 → 48 | 8V → 16U | 5V → 3U |
| cross/seen | h06 | released-include-generic | 2 | 48 → 48 | 8V → 16U | 5V → 3U |
| cross/seen | h06 | released-plain-custom | 1 | 22 → 22 | 8V → 3U | 5V → 8V |
| cross/seen | h06 | released-plain-custom | 2 | 22 → 22 | 8V → 3U | 5V → 8V |
| cross/seen | h06 | released-plain-generic | 1 | 22 → 22 | 8V → 3U | 5V → 3U |
| cross/seen | h06 | released-plain-generic | 2 | 22 → 22 | 8V → 3U | 5V → 3U |
| cross/seen | h11 | released-include-custom | 1 | 99 → 99 | 8V → 31U | 5V → 8V |
| cross/seen | h11 | released-include-custom | 2 | 99 → 99 | 8V → 31U | 5V → 8V |
| cross/seen | h11 | released-include-generic | 1 | 99 → 99 | 8V → 31U | 5V → 3U |
| cross/seen | h11 | released-include-generic | 2 | 99 → 99 | 8V → 31U | 5V → 3U |
| cross/seen | h11 | released-plain-custom | 1 | 47 → 47 | 8V → 5U | 5V → 8V |
| cross/seen | h11 | released-plain-custom | 2 | 47 → 47 | 8V → 5U | 5V → 8V |
| cross/seen | h11 | released-plain-generic | 1 | 47 → 47 | 8V → 5U | 5V → 3U |
| cross/seen | h11 | released-plain-generic | 2 | 47 → 47 | 8V → 5U | 5V → 3U |

## Standalone SQL prefixes

For each listed comparison the engine selects the largest positive ΔB with deterministic tie-breaking. Run each file against each build in its own empty disposable cluster only. These prefixes preserve the history through the offending key and omit later controls.

- [initial/bridge](witnesses/initial-bridge-t002808-hot.sql) — t002808, released-analyze, hot, 8 → 22 B.
- [newfirst/bridge](witnesses/newfirst-bridge-h06-hot.sql) — h06, released-analyze, hot, 8 → 22 B.
- [newprior7/seen](witnesses/newprior7-seen-h11-hot.sql) — h11, released-analyze, hot, 8 → 31 B.
- [horizon/seen](witnesses/horizon-seen-t002844-hot.sql) — t002844, pinned-after, hot, 8 → 22 B.
- [cross/seen](witnesses/cross-seen-h11-hot.sql) — h11, released-include-custom, hot, 8 → 31 B.
