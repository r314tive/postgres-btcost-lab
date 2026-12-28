# Workbench results for the B-tree feedback budget

1511 completed cluster runs, 10923 recorded plan roots and 0 shared block reads at the roots.

Ten vs compact matched on 194 sequences. Compared 428 automatic executions. Disagreements in prior B, path, cost, B or plan generation occurred in 0 sequences.

All rows compare with project. Bridge uses the identical SQL and the project run from classic. B counts root buffer hits plus reads. W, T and L count lower, equal and higher B. The sequence includes the prior once. Separate rows share fixtures, so compare only within a row.

| Stage / variant | Bytes | Query W / T / L | Max ΔB | Sequence W / T / L | Max ΔB | B project → variant |
|---|---:|---:|---:|---:|---:|---:|
| cut/compact | 12 | 4 / 16 / 0 | +0 | 2 / 8 / 0 | +0 | 322 → 308 |
| cut/ten | 10 | 4 / 16 / 0 | +0 | 2 / 8 / 0 | +0 | 322 → 308 |
| cut/eight | 8 | 4 / 16 / 0 | +0 | 2 / 8 / 0 | +0 | 322 → 308 |
| cut/xid | 8 | 8 / 8 / 4 | +12 | 2 / 4 / 4 | +10 | 322 → 342 |
| cut/six | 6 | 4 / 16 / 0 | +0 | 2 / 8 / 0 | +0 | 322 → 308 |
| cut/four | 4 | 8 / 8 / 4 | +12 | 2 / 4 / 4 | +10 | 322 → 342 |
| cut/packed | 4 | 4 / 16 / 0 | +0 | 2 / 8 / 0 | +0 | 322 → 308 |
| cut/three | 3 | 4 / 16 / 0 | +0 | 2 / 8 / 0 | +0 | 322 → 308 |
| cut/two | 2 | 5 / 14 / 1 | +14 | 2 / 7 / 1 | +11 | 322 → 319 |
| cut/one | 1 | 9 / 6 / 5 | +14 | 2 / 3 / 5 | +11 | 322 → 353 |
| cut/zero | 0 | 10 / 4 / 6 | +14 | 2 / 2 / 6 | +11 | 322 → 364 |
| duel/compact | 12 | 40 / 28 / 24 | +17 | 12 / 8 / 12 | +57 | 1266 → 1420 |
| duel/ten | 10 | 40 / 28 / 24 | +17 | 12 / 8 / 12 | +57 | 1266 → 1420 |
| duel/six | 6 | 44 / 24 / 24 | +17 | 14 / 6 / 12 | +57 | 1266 → 1406 |
| duel/three | 3 | 44 / 24 / 24 | +17 | 14 / 6 / 12 | +57 | 1266 → 1406 |
| classic/six | 6 | 16 / 220 / 0 | +0 | 8 / 110 / 0 | +0 | 5095 → 5039 |
| classic/three | 3 | 16 / 220 / 0 | +0 | 8 / 110 / 0 | +0 | 5095 → 5039 |
| gate/extent | 6 | 20 / 16 / 10 | +17 | 7 / 5 / 4 | +57 | 633 → 681 |
| gate/horizon | 6 | 18 / 19 / 9 | +16 | 8 / 6 / 2 | +57 | 633 → 659 |
| gate/lease | 6 | 14 / 25 / 7 | +3 | 10 / 6 / 0 | +0 | 633 → 596 |
| gate/leasesmall | 3 | 14 / 25 / 7 | +3 | 10 / 6 / 0 | +0 | 633 → 596 |
| stress/compact | 12 | 26 / 22 / 8 | +13 | 10 / 10 / 2 | +5 | 844 → 804 |
| stress/ten | 10 | 26 / 22 / 8 | +13 | 10 / 10 / 2 | +5 | 844 → 804 |
| stress/six | 6 | 28 / 18 / 10 | +13 | 10 / 8 / 4 | +7 | 844 → 818 |
| stress/three | 3 | 24 / 22 / 10 | +13 | 8 / 10 / 4 | +7 | 844 → 832 |
| stress/tiny | 2 | 4 / 52 / 0 | +0 | 2 / 20 / 0 | +0 | 844 → 830 |
| stress/lease | 6 | 22 / 24 / 10 | +10 | 14 / 6 / 2 | +7 | 844 → 800 |
| stress/leasesmall | 3 | 18 / 28 / 10 | +10 | 12 / 8 / 2 | +7 | 844 → 814 |
| bridge/compact | 12 | 16 / 220 / 0 | +0 | 8 / 110 / 0 | +0 | 5095 → 5039 |
| bridge/ten | 10 | 16 / 220 / 0 | +0 | 8 / 110 / 0 | +0 | 5095 → 5039 |
| repair/holdten | 10 | 26 / 55 / 13 | +13 | 17 / 18 / 2 | +10 | 1379 → 1327 |
| repair/early | 8 | 26 / 55 / 13 | +13 | 17 / 18 / 2 | +10 | 1379 → 1327 |
| repair/earlyoid | 4 | 28 / 53 / 13 | +13 | 18 / 17 / 2 | +10 | 1379 → 1320 |
| twins/compact | 12 | 18 / 0 / 6 | +11 | 6 / 0 / 6 | +9 | 426 → 422 |
| twins/ten | 10 | 18 / 0 / 6 | +11 | 6 / 0 / 6 | +9 | 426 → 422 |
| twins/holdten | 10 | 18 / 0 / 6 | +11 | 6 / 0 / 6 | +9 | 426 → 422 |
| twins/early | 8 | 18 / 0 / 6 | +11 | 6 / 0 / 6 | +9 | 426 → 422 |
| twins/earlyoid | 4 | 18 / 0 / 6 | +11 | 6 / 0 / 6 | +9 | 426 → 422 |
| detail/probe | 12 | 9 / 0 / 3 | +11 | 3 / 0 / 3 | +9 | 213 → 211 |
| fit/fit | 4 | 0 / 122 / 0 | +0 | 0 / 51 / 0 | +0 | 1876 → 1876 |
| fit/fitten | 10 | 0 / 122 / 0 | +0 | 0 / 51 / 0 | +0 | 1876 → 1876 |

## Selected paired executions

First round. Each vector starts with the paid prior, followed by the named automatic probes. G is the generic plan generation per automatic execution for the tested variant. Controls after the writer finished are excluded.

| Stage / variant | Case | Arm | Automatic probes | Project B | Variant B | G |
|---|---|---|---|---|---|---|
| duel/compact | committed | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 22 / 3 | 1 / 1 / 1 |
| duel/compact | live | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 21 / 3 | 1 / 1 |
| duel/compact | live | pinned-between | hot / cold | 22 / 8 / 5 | 22 / 21 / 3 | 1 / 1 |
| duel/compact | live | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 8 / 5 | 1 / 2 / 2 |
| duel/compact | live | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 21 / 3 | 1 / 1 / 1 |
| duel/compact | quiet | pinned-noop | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 3 / 3 | 1 / 1 / 1 |
| duel/compact | refreshed | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 21 / 3 | 1 / 1 |
| duel/compact | repeat | pinned-discard | warm / hot / again0 / again1 / again2 / cold | 22 / 8 / 5 / 5 / 5 / 5 / 5 | 22 / 3 / 8 / 5 / 5 / 5 / 5 | 1 / 2 / 2 / 2 / 2 / 2 |
| duel/compact | repeat | pinned-reuse | warm / hot / again0 / again1 / again2 / cold | 22 / 8 / 5 / 5 / 5 / 5 / 5 | 22 / 3 / 21 / 21 / 21 / 21 / 3 | 1 / 1 / 1 / 1 / 1 / 1 |
| duel/compact | t002844 | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| duel/compact | t002844 | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| duel/compact | unrelated | pinned-between | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| gate/extent | committed | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 22 / 3 | 1 / 1 / 1 |
| gate/extent | live | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| gate/extent | live | pinned-between | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| gate/extent | live | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 8 / 5 | 1 / 2 / 2 |
| gate/extent | live | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 21 / 3 | 1 / 1 / 1 |
| gate/extent | quiet | pinned-noop | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 3 / 3 | 1 / 1 / 1 |
| gate/extent | refreshed | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 21 / 3 | 1 / 1 |
| gate/extent | repeat | pinned-discard | warm / hot / again0 / again1 / again2 / cold | 22 / 8 / 5 / 5 / 5 / 5 / 5 | 22 / 3 / 8 / 5 / 5 / 5 / 5 | 1 / 2 / 2 / 2 / 2 / 2 |
| gate/extent | repeat | pinned-reuse | warm / hot / again0 / again1 / again2 / cold | 22 / 8 / 5 / 5 / 5 / 5 / 5 | 22 / 3 / 21 / 21 / 21 / 21 / 3 | 1 / 1 / 1 / 1 / 1 / 1 |
| gate/extent | t002844 | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| gate/extent | t002844 | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| gate/extent | unrelated | pinned-between | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| gate/lease | committed | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| gate/lease | live | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| gate/lease | live | pinned-between | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| gate/lease | live | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 8 / 5 | 1 / 2 / 2 |
| gate/lease | live | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 8 / 5 | 1 / 2 / 2 |
| gate/lease | quiet | pinned-noop | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 3 / 3 | 1 / 1 / 1 |
| gate/lease | refreshed | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| gate/lease | repeat | pinned-discard | warm / hot / again0 / again1 / again2 / cold | 22 / 8 / 5 / 5 / 5 / 5 / 5 | 22 / 3 / 8 / 5 / 5 / 5 / 5 | 1 / 2 / 2 / 2 / 2 / 2 |
| gate/lease | repeat | pinned-reuse | warm / hot / again0 / again1 / again2 / cold | 22 / 8 / 5 / 5 / 5 / 5 / 5 | 22 / 3 / 8 / 5 / 5 / 5 / 5 | 1 / 2 / 2 / 2 / 2 / 2 |
| gate/lease | t002844 | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| gate/lease | t002844 | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| gate/lease | unrelated | pinned-between | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| stress/ten | high | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| stress/ten | high | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| stress/ten | low | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| stress/ten | low | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| stress/ten | medium | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| stress/ten | medium | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| stress/ten | off | pinned-between | hot / cold | 22 / 8 / 6 | 22 / 8 / 6 | 1 / 1 |
| stress/ten | off | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| stress/ten | off | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 18 / 3 | 1 / 1 / 1 |
| stress/ten | same | pinned-discard | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 3 / 10 / 5 / 5 | 1 / 2 / 2 / 2 |
| stress/ten | same | pinned-reuse | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 3 / 16 / 3 / 3 | 1 / 1 / 1 / 1 |
| stress/six | high | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| stress/six | high | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| stress/six | low | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| stress/six | low | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| stress/six | medium | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| stress/six | medium | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| stress/six | off | pinned-between | hot / cold | 22 / 8 / 6 | 22 / 18 / 3 | 1 / 1 |
| stress/six | off | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| stress/six | off | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 18 / 3 | 1 / 1 / 1 |
| stress/six | same | pinned-discard | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 3 / 10 / 5 / 5 | 1 / 2 / 2 / 2 |
| stress/six | same | pinned-reuse | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 3 / 16 / 3 / 3 | 1 / 1 / 1 / 1 |
| stress/three | high | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| stress/three | high | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| stress/three | low | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| stress/three | low | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| stress/three | medium | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| stress/three | medium | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| stress/three | off | pinned-between | hot / cold | 22 / 8 / 6 | 22 / 18 / 3 | 1 / 1 |
| stress/three | off | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| stress/three | off | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 18 / 3 | 1 / 1 / 1 |
| stress/three | same | pinned-discard | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 3 / 10 / 5 / 5 | 1 / 2 / 2 / 2 |
| stress/three | same | pinned-reuse | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 3 / 16 / 3 / 3 | 1 / 1 / 1 / 1 |
| stress/tiny | high | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| stress/tiny | high | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| stress/tiny | low | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| stress/tiny | low | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| stress/tiny | medium | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| stress/tiny | medium | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| stress/tiny | off | pinned-between | hot / cold | 22 / 8 / 6 | 22 / 8 / 6 | 1 / 1 |
| stress/tiny | off | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 8 / 5 / 6 | 1 / 2 / 2 |
| stress/tiny | off | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 8 / 5 / 6 | 1 / 1 / 1 |
| stress/tiny | same | pinned-discard | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 8 / 7 / 5 / 5 | 1 / 2 / 2 / 2 |
| stress/tiny | same | pinned-reuse | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 8 / 7 / 5 / 5 | 1 / 1 / 1 / 1 |
| repair/holdten | committed | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| repair/holdten | high | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| repair/holdten | high | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| repair/holdten | live | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| repair/holdten | live | pinned-between | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| repair/holdten | live | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 8 / 5 | 1 / 2 / 2 |
| repair/holdten | live | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 8 / 5 | 1 / 2 / 2 |
| repair/holdten | low | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| repair/holdten | low | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| repair/holdten | medium | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| repair/holdten | medium | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| repair/holdten | off | pinned-between | hot / cold | 22 / 8 / 6 | 22 / 8 / 6 | 1 / 1 |
| repair/holdten | off | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| repair/holdten | off | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| repair/holdten | quiet | pinned-noop | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 3 / 3 | 1 / 1 / 1 |
| repair/holdten | refreshed | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| repair/holdten | repeat | pinned-discard | warm / hot / again0 / again1 / again2 / cold | 22 / 8 / 5 / 5 / 5 / 5 / 5 | 22 / 3 / 8 / 5 / 5 / 5 / 5 | 1 / 2 / 2 / 2 / 2 / 2 |
| repair/holdten | repeat | pinned-reuse | warm / hot / again0 / again1 / again2 / cold | 22 / 8 / 5 / 5 / 5 / 5 / 5 | 22 / 3 / 8 / 5 / 5 / 5 / 5 | 1 / 2 / 2 / 2 / 2 / 2 |
| repair/holdten | same | pinned-discard | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 3 / 10 / 5 / 5 | 1 / 2 / 2 / 2 |
| repair/holdten | same | pinned-reuse | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 3 / 10 / 5 / 5 | 1 / 2 / 2 / 2 |
| repair/holdten | stale1133 | pinned-before | hot / cold | 22 / 8 / 6 | 22 / 21 / 3 | 1 / 1 |
| repair/holdten | stale759 | pinned-before | hot / cold | 22 / 8 / 6 | 22 / 15 / 3 | 1 / 1 |
| repair/holdten | t002844 | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| repair/holdten | t002844 | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| repair/holdten | unrelated | pinned-between | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| repair/early | committed | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| repair/early | high | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| repair/early | high | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| repair/early | live | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| repair/early | live | pinned-between | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| repair/early | live | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 8 / 5 | 1 / 2 / 2 |
| repair/early | live | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 8 / 5 | 1 / 2 / 2 |
| repair/early | low | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| repair/early | low | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| repair/early | medium | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| repair/early | medium | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| repair/early | off | pinned-between | hot / cold | 22 / 8 / 6 | 22 / 8 / 6 | 1 / 1 |
| repair/early | off | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| repair/early | off | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| repair/early | quiet | pinned-noop | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 3 / 3 | 1 / 1 / 1 |
| repair/early | refreshed | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| repair/early | repeat | pinned-discard | warm / hot / again0 / again1 / again2 / cold | 22 / 8 / 5 / 5 / 5 / 5 / 5 | 22 / 3 / 8 / 5 / 5 / 5 / 5 | 1 / 2 / 2 / 2 / 2 / 2 |
| repair/early | repeat | pinned-reuse | warm / hot / again0 / again1 / again2 / cold | 22 / 8 / 5 / 5 / 5 / 5 / 5 | 22 / 3 / 8 / 5 / 5 / 5 / 5 | 1 / 2 / 2 / 2 / 2 / 2 |
| repair/early | same | pinned-discard | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 3 / 10 / 5 / 5 | 1 / 2 / 2 / 2 |
| repair/early | same | pinned-reuse | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 3 / 10 / 5 / 5 | 1 / 2 / 2 / 2 |
| repair/early | stale1133 | pinned-before | hot / cold | 22 / 8 / 6 | 22 / 21 / 3 | 1 / 1 |
| repair/early | stale759 | pinned-before | hot / cold | 22 / 8 / 6 | 22 / 15 / 3 | 1 / 1 |
| repair/early | t002844 | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| repair/early | t002844 | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| repair/early | unrelated | pinned-between | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| repair/earlyoid | committed | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| repair/earlyoid | high | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| repair/earlyoid | high | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| repair/earlyoid | live | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| repair/earlyoid | live | pinned-between | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| repair/earlyoid | live | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 8 / 5 | 1 / 2 / 2 |
| repair/earlyoid | live | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 8 / 5 | 1 / 2 / 2 |
| repair/earlyoid | low | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| repair/earlyoid | low | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| repair/earlyoid | medium | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| repair/earlyoid | medium | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| repair/earlyoid | off | pinned-between | hot / cold | 22 / 8 / 6 | 22 / 8 / 6 | 1 / 1 |
| repair/earlyoid | off | pinned-discard | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| repair/earlyoid | off | pinned-reuse | warm / hot / cold | 22 / 8 / 5 / 6 | 22 / 3 / 8 / 6 | 1 / 2 / 2 |
| repair/earlyoid | quiet | pinned-noop | warm / hot / cold | 22 / 8 / 5 / 5 | 22 / 3 / 3 / 3 | 1 / 1 / 1 |
| repair/earlyoid | refreshed | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 8 / 5 | 1 / 1 |
| repair/earlyoid | repeat | pinned-discard | warm / hot / again0 / again1 / again2 / cold | 22 / 8 / 5 / 5 / 5 / 5 / 5 | 22 / 3 / 8 / 5 / 5 / 5 / 5 | 1 / 2 / 2 / 2 / 2 / 2 |
| repair/earlyoid | repeat | pinned-reuse | warm / hot / again0 / again1 / again2 / cold | 22 / 8 / 5 / 5 / 5 / 5 / 5 | 22 / 3 / 8 / 5 / 5 / 5 / 5 | 1 / 2 / 2 / 2 / 2 / 2 |
| repair/earlyoid | same | pinned-discard | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 3 / 10 / 5 / 5 | 1 / 2 / 2 / 2 |
| repair/earlyoid | same | pinned-reuse | warm / again0 / hot / cold | 22 / 8 / 7 / 5 / 5 | 22 / 3 / 10 / 5 / 5 | 1 / 2 / 2 / 2 |
| repair/earlyoid | stale1133 | pinned-before | hot / cold | 22 / 8 / 6 | 22 / 21 / 3 | 1 / 1 |
| repair/earlyoid | stale759 | pinned-before | hot / cold | 22 / 8 / 6 | 22 / 15 / 3 | 1 / 1 |
| repair/earlyoid | t002844 | pinned-after | hot / cold | 21 / 8 / 6 | 21 / 8 / 6 | 1 / 1 |
| repair/earlyoid | t002844 | pinned-before | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
| repair/earlyoid | unrelated | pinned-between | hot / cold | 22 / 8 / 5 | 22 / 3 / 3 | 1 / 1 |
