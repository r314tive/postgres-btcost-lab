"""One-cell separator intervention, fresh statistics, fixed text multiset.

Use cacheflip_pivot.d.render1(q, fixture(q)) then hp.p.keys(q, probe).
No hook is active in fixture(). Verify lab_leaves from AUX independently:
[i for i,row in enumerate(x['aux']['leaves']) if i and row[1]==0]
must equal q['cuts']. The no-cut sentinel is q['target_pages']-2.
"""
from itertools import accumulate

if __package__:
    from . import cacheflip_stress as g
else:
    import cacheflip_stress as g

hp = g.hp
NAMES = ['base', 'btvisits', 'btedgeonly', 'btmeter']

# b, K, N, width, donor, receiver, original aligned leaf, exact m(1..8).
# The two distant controls have no alignment and no intervention.
DESIGN = (
    (8, 99, 25082, 138, 34, 38, 36, [89,178,263,314,348,412,450,554]),
    (8, 151, 38903, 184, 86, 97, 86, [77,176,289,445,532,576,656,842]),
    (8, 123, 31343, 248, 86, 102, 85, [112,223,324,385,423,499,541,661]),
    (8, 167, 43302, 125, 48, 156, 154, [84,196,323,500,600,650,742,958]),
    (32, 43, 42154, 287, 13, 16, 14, [96,162,222,301,396,522,606,786]),
    (32, 39, 39020, 217, 19, 22, 20, [28,76,146,222,326,427,574,794]),
    (32, 31, 30251, 243, 25, 29, 26, [68,115,158,216,286,380,446,588]),
    (8, 39, 33449, 157, 0, 0, 0, [59,108,161,192,228,260,322,371]),
    (32, 129, 39552, 306, 0, 0, 0, [70,170,260,367,455,510,596,712]),
)


def stream():
    for idx, (b, K, n, w, src, dst, first, sizes) in enumerate(DESIGN):
        L = 261 if b == 8 else 1051
        leaves = (n+L-1)//L
        P = leaves+2
        per, rem = divmod(n, K)
        original = [per + (j < rem) for j in range(K)]
        ranks = [(per-1)*((5*j + 3*idx + 1) % 8)//7 for j in range(8)]
        offsets = [K*r for r in ranks]
        assert sorted(set(sizes)) == sizes and len(sizes) == 8
        assert max(i+v for i,v in enumerate(offsets,1)) < per*K
        if first:
            assert K in (P-1, P) and 8 < src < rem < dst <= K
            moved = per*K + src
            assert sum(sizes) < moved < n
            stage = 'separator'
            group = f'sep-b{b}-p{P}'
        else:
            assert K*3 < P or K > P*3
            stage = 'control'
            moved = 0
            group = f'sep-b{b}-control'
        for swap in ((0,1) if first else (0,)):
            groups = original.copy()
            if swap:
                groups[src-1] -= 1
                groups[dst-1] += 1
            assert sorted(groups) == sorted(original)
            cuts = [e//L for e in accumulate(groups) if e < n and e%L == 0]
            assert cuts == ([first] if first and not swap else [])
            vs = NAMES[::(-1 if (idx+swap)%2 else 1)]
            tag = f'{group}-swap{swap}'
            q = dict(tag=tag, group=group, block=b, n=n, width=w, k=19, initial=76,
                     actual=K, extra=0, per=per, L=L, leaves=leaves, target_pages=P,
                     swap=swap, src=src, dst=dst, moved=moved, groups=groups,
                     cuts=cuts, cut=cuts[0] if cuts else leaves, original_cut=first,
                     layout='fan', panel=stage, sizes=sizes.copy(), ranks=ranks.copy(),
                     offsets=offsets.copy(), salt=9383+61*idx, ndv_a=9, head_a=1,
                     hook=hp.d.c.LIB, hook_build=hp.d.c.BUILD, arms=hp.p.p.ARM,
                     meter=hp.d.PLUGIN[str(b)], client=g.old.u.pr.CLIENT[str(b)])
            yield tag, dict(hp.p.v.params(q, stage), order=vs, runs=15, reps=11)


def fixture(q):
    sql = g.fixture(q)
    n, K, L = q['n'], q['actual'], q['L']
    src, dst, moved = q['src'], q['dst'], q['moved']
    # Change both the data expression and the per-row check, then check
    # actual group sizes and prefix sums against an independent Python list.
    before = f"CASE WHEN i={n} AND 0=1 THEN {K+1} ELSE 1+(i-1)%{K} END"
    assert q['extra'] == 0 and sql.count(before) == 2
    expr = f"1+(i-1)%{K}"
    if q['swap']:
        assert 0 < moved < n
        expr = f"CASE WHEN i={moved} THEN {dst} ELSE {expr} END"
    sql = sql.replace(before, expr)
    if moved:
        tenant = dst if q['swap'] else src
        sql += rf"""
SELECT 1 / ((count(*)=1 AND bool_and(tenant_id={tenant}
    AND a=rpad('s0000900',{q['width']},'x')))::int) AS donor_ok
FROM t WHERE id={hp.p.ID+43*moved} \gset
"""
    lengths = ','.join(map(str, q['groups']))
    cuts = ','.join(map(str, q['cuts']))
    return sql+rf"""
WITH lens AS (
  SELECT tenant_id, count(*)::int AS len FROM t GROUP BY tenant_id
), ends AS (
  SELECT tenant_id, len, sum(len) OVER (ORDER BY tenant_id) AS e FROM lens
)
SELECT 1 / ((array_agg(len ORDER BY tenant_id)=ARRAY[{lengths}]
    AND coalesce(array_agg((e/{L})::int ORDER BY e)
      FILTER (WHERE e<{n} AND e%{L}=0), ARRAY[]::int[])=ARRAY[{cuts}]::int[])::int)
    AS sep_ok FROM ends \gset
"""
