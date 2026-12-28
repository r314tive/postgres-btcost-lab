# Two keys in 20 PostgreSQL tests

Read 160 of 160 possible records across the observed rounds and checked 960 plans. Each pair shows **key 8 / key 7** (cold / hot). B counts shared and local buffer hits and reads at the plan root. Each root returned one row in one loop. EXPLAIN alone cannot verify the values.

## First check

Check t002643 RA #1. Here project lost the most to v2 across both keys (6 / 1). Compare U−V, leaf counts, LP_DEAD and heap blocks on a separate copy. Keep the cheap lookup of key 7 on t002854 RA.

## After release and ANALYZE

B and path shape matched on 240 of 240 available plans. The full set has 240. Shape includes node types and index names. Agreement on those fields cannot establish binary identity.

| Build | Free plans matched | Forced plans matched |
|---|---:|---:|
| base | 20 of 20 | 40 of 40 |
| v2 | 20 of 20 | 40 of 40 |
| tail | 20 of 20 | 40 of 40 |
| project | 20 of 20 | 40 of 40 |

## Repeats and controls

I repeated 80 case and build combinations. In 0 queries B or shape changed between runs. A/A also requires independent loads of the same binary.

0 forced plans missed the intended path. I exclude those from U−V and keep the free plans. In 0 forced controls, B or the path varied across builds. Dropping an index can change the scan type.

## Where project lost

Count one case and round with both builds. A loss means more accesses. A win saves accesses on at least one key without losing on the other.

| Reference | Pairs | Both worse | One worse, one tied | Trade-off | Both tied | Win |
|---|---:|---:|---:|---:|---:|---:|
| v2 | 40 | 8 | 0 | 22 | 10 | 0 |
| base | 40 | 8 | 0 | 16 | 14 | 2 |
| tail | 40 | 8 | 0 | 16 | 16 | 0 |

PA and PV keep the transaction open. RA and RV release it before maintenance. A is ANALYZE and V is VACUUM with index cleanup and ANALYZE. In paths U means acct_u, V acct_ver and S a sequential scan. Prefix B means bitmap and O index only.

Each case uses matched rounds. Δ is project − v2. U−V compares forced paths on project for the same rounds when both paths are verified. The last column gives the share p of requests for key 7 where project costs strictly less. Check the ranges below if the sign differs between runs.

| Load | State | Pairs | v2 | project | v2 → project | Δ | U−V | Both worse | project wins |
|---|---|---:|---:|---:|---|---:|---:|---:|---|
| t002643 | PA | 2 | 3 / 16 | 9 / 9 | U/U → S/S | 6 / -7 | -2 / 11 | 0 | p > 6/13 |
| t002643 | PV | 2 | 3 / 16 | 9 / 9 | U/U → S/S | 6 / -7 | -2 / 11 | 0 | p > 6/13 |
| t002643 | RA | 2 | 3 / 8 | 9 / 9 | U/U → S/S | 6 / 1 | -2 / 3 | 2 | never |
| t002643 | RV | 2 | 3 / 3 | 3 / 3 | U/U → U/U | 0 / 0 | -2 / -2 | 0 | tie |
| t002808 | PA | 2 | 3 / 21 | 5 / 5 | U/U → V/V | 2 / -16 | -2 / 16 | 0 | p > 1/9 |
| t002808 | PV | 2 | 3 / 21 | 5 / 5 | U/U → V/V | 2 / -16 | -2 / 16 | 0 | p > 1/9 |
| t002808 | RA | 2 | 3 / 3 | 5 / 5 | U/U → V/V | 2 / 2 | -2 / -2 | 2 | never |
| t002808 | RV | 2 | 3 / 3 | 3 / 3 | U/U → U/U | 0 / 0 | -2 / -2 | 0 | tie |
| t002827 | PA | 2 | 4 / 8 | 5 / 5 | U/U → V/V | 1 / -3 | -1 / 3 | 0 | p > 1/4 |
| t002827 | PV | 2 | 4 / 8 | 5 / 5 | U/U → V/V | 1 / -3 | -1 / 3 | 0 | p > 1/4 |
| t002827 | RA | 2 | 4 / 4 | 5 / 5 | U/U → V/V | 1 / 1 | -1 / -1 | 2 | never |
| t002827 | RV | 2 | 4 / 4 | 4 / 4 | U/U → U/U | 0 / 0 | -1 / -1 | 0 | tie |
| t002844 | PA | 2 | 3 / 21 | 5 / 5 | U/U → V/V | 2 / -16 | -2 / 16 | 0 | p > 1/9 |
| t002844 | PV | 2 | 3 / 21 | 5 / 5 | U/U → V/V | 2 / -16 | -2 / 16 | 0 | p > 1/9 |
| t002844 | RA | 2 | 3 / 3 | 5 / 5 | U/U → V/V | 2 / 2 | -2 / -2 | 2 | never |
| t002844 | RV | 2 | 3 / 3 | 3 / 3 | U/U → U/U | 0 / 0 | -2 / -2 | 0 | tie |
| t002854 | PA | 2 | 4 / 304 | 5 / 5 | BU/BU → BV/BV | 1 / -299 | -1 / 299 | 0 | p > 1/300 |
| t002854 | PV | 2 | 4 / 304 | 5 / 5 | BU/BU → BV/BV | 1 / -299 | -1 / 299 | 0 | p > 1/300 |
| t002854 | RA | 2 | 4 / 304 | 5 / 5 | BU/BU → BV/BV | 1 / -299 | -1 / 299 | 0 | p > 1/300 |
| t002854 | RV | 2 | 4 / 5 | 4 / 5 | BU/BU → BU/BU | 0 / 0 | -1 / 0 | 0 | tie |

## Release and maintenance

For each round, Δ compares the free plans on project and v2. U−V compares the two forced plans on project. Each entry averages paired differences over complete groups of four in a load and round. The last column is (RV−PV)−(RA−PA). It measures how VACUUM changes the effect of release.

| Load | Y | Groups | RA−PA | RV−PV | PV−PA | RV−RA | Interaction |
|---|---|---:|---:|---:|---:|---:|---:|
| t002643 | Δ | 2 | 0 / 8 | -6 / 7 | 0 / 0 | -6 / -1 | -6 / -1 |
| t002643 | U−V | 2 | 0 / -8 | 0 / -13 | 0 / 0 | 0 / -5 | 0 / -5 |
| t002808 | Δ | 2 | 0 / 18 | -2 / 16 | 0 / 0 | -2 / -2 | -2 / -2 |
| t002808 | U−V | 2 | 0 / -18 | 0 / -18 | 0 / 0 | 0 / 0 | 0 / 0 |
| t002827 | Δ | 2 | 0 / 4 | -1 / 3 | 0 / 0 | -1 / -1 | -1 / -1 |
| t002827 | U−V | 2 | 0 / -4 | 0 / -4 | 0 / 0 | 0 / 0 | 0 / 0 |
| t002844 | Δ | 2 | 0 / 18 | -2 / 16 | 0 / 0 | -2 / -2 | -2 / -2 |
| t002844 | U−V | 2 | 0 / -18 | 0 / -18 | 0 / 0 | 0 / 0 | 0 / 0 |
| t002854 | Δ | 2 | 0 / 0 | -1 / 299 | 0 / 0 | -1 / 299 | -1 / 299 |
| t002854 | U−V | 2 | 0 / 0 | 0 / -299 | 0 / 0 | 0 / -299 | 0 / -299 |

The differences include the effects of warm-up. Repeated accesses count again. Elapsed time needs a separate test.

## Query mix

For p between 0 and 1 the expected difference is (1−p)·Δcold + p·Δhot. The loads have equal weight and a common share p. Each row uses only rounds available for all five loads. I picked these cases after seeing the original losses.

| State | Rounds | All five, Δ | project wins | Without t002854, Δ | project wins |
|---|---:|---:|---|---:|---|
| PA | 2 | (12/5) / (-341/5) | p > 12/353 | (11/4) / (-21/2) | p > 11/53 |
| PV | 2 | (12/5) / (-341/5) | p > 12/353 | (11/4) / (-21/2) | p > 11/53 |
| RA | 2 | (12/5) / (-293/5) | p > 12/305 | (11/4) / (3/2) | never |
| RV | 2 | 0 / 0 | tie | 0 / 0 | tie |

On t002854 RA alone Δ is 1 / -299. Project wins when p > 1/300. The original break-even point was 1/300.

## Alternatives to project

For at least one of the first four RA loads, require a double loss for project against v2 and an improvement on at least one key in every round. Reject any loss against project on either key in any of the 20 cases. On t002854 RA also require acct_ver with B ≤ 5 for key 7.

| Build | RA cases improved | Losses by key, round and case | Kept t002854 | B rule passed |
|---|---:|---:|---|---|
| base | 4 | 18 | yes | no |
| v2 | 4 | 22 | no | no |
| tail | 4 | 16 | yes | no |

This test covers the observed free plans. Check the horizon, result values, load order, planning time and client time separately before changing the formula. A new formula needs a fresh sample.
