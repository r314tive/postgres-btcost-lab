"""Ordered-prefix stress, using two adjacent skip-scan regimes.

Only the final tenant cell differs inside each matched pair. The terminal
control changes neither tenant count nor distribution between histories.
The first five small or large keys in each experiment use the same eight
bindings. A key's index in sizes is one-based in the client protocol.
"""
if __package__:
    from . import tid_only as old
else:
    import tid_only as old

hp = old.hp
NAMES = old.NAMES

# Block, leaves, text width, target generic count N/D_a, eight actual counts.
# Several hundred narrow background classes lower the unknown-parameter
# estimate. The two high targets may instead keep the generic on I.
DESIGN = (
    (8, 82, 178, 39, [3, 5, 11, 45, 54, 529, 1185, 3657]),
    (8, 111, 121, 84, [4, 9, 14, 98, 116, 638, 2073, 6147]),
    (8, 137, 239, 133, [5, 13, 23, 147, 195, 876, 3051, 9092]),
    (8, 156, 162, 330, [7, 18, 30, 396, 491, 1207, 3734, 5811]),
    (32, 26, 263, 16, [2, 3, 5, 18, 22, 451, 1345, 4221]),
    (32, 35, 169, 47, [3, 5, 7, 56, 73, 690, 1910, 7342]),
    (32, 43, 217, 115, [3, 6, 9, 165, 247, 850, 2555, 8583]),
    (8, 119, 191, None, [3, 7, 14, 61, 97, 163, 302, 520]),
)


def stream():
    for j, (b, leaves, width, target, sizes) in enumerate(DESIGN):
        L = 261 if b == 8 else 1051
        n = L*leaves - L*2//5
        K = leaves + 1 if target else 3*leaves
        g = n//K
        d = round(n/target) if target else 9
        head = min(73, d-8)
        ranks = [(g-1)*((5*i+3*j+1) % 8)//7 for i in range(8)]
        offsets = [r*K for r in ranks]
        group = f'flip-b{b}-d{j}' if target else f'flip-b{b}-control'
        assert head >= 1 and sum(sizes)+d < n and 10*d < n
        assert sorted(set(sizes)) == sizes and len(sizes) == 8
        assert K > 8 and max(i+v for i, v in enumerate(offsets, 1)) < n
        for extra in ((j%2, 1-j%2) if target else (0,)):
            tag = f'{group}-x{extra}'
            vs = NAMES[::(-1 if (j+extra)%2 else 1)]
            q = dict(tag=tag, k=19, initial=76, n=n, width=width, block=b,
                     layout='fan', arms=hp.p.p.ARM, sizes=sizes.copy(),
                     hook=hp.d.c.LIB, hook_build=hp.d.c.BUILD, L=L, per=g,
                     actual=K+extra, ranks=ranks.copy(), offsets=offsets.copy(),
                     panel=('above' if extra else 'below') if target else 'far',
                     group=group, extra=extra, leaves=K-1, target_pages=leaves+2,
                     ndv_a=d, head_a=head, salt=5219+43*j)
            q = hp.p.v.params(q, 'flip' if target else 'control')
            yield tag, dict(q, order=vs+vs[::-1], runs=15, reps=3,
                            client=old.u.pr.CLIENT[str(b)])


def fixture(q):
    # Reuse the pinned id mapping, hook checks and prior of tid_only.
    # No generated probe or client side effects. Refresh all three columns.
    sql = hp.s.s.fixture(q)
    n, K, d = q['n'], q['actual']-q['extra'], q['ndv_a']
    head, tail = q['head_a'], d-8-q['head_a']
    # Unpinned rows have pos=1..n-8. Their last row always maps to a=900.
    end = sum(q['sizes'])-8
    for before, after in (
        (f"1+(i-1)%{q['actual']},",
         f"CASE WHEN i={n} AND {q['extra']}=1 THEN {K+1} ELSE 1+(i-1)%{K} END,"),
        ('ELSE 900 END)::text',
         f"WHEN pos<={end+tail} THEN 10000+pos-{end} "
         f"ELSE 900+({n-8}-pos)%{head} END)::text"),
        ('hashint4(i+147)', f"hashint4(i+{q['salt']})"),
    ):
        assert sql.count(before) == 1
        sql = sql.replace(before, after)
    checks = []
    for j, (m, off) in enumerate(zip(q['sizes'], q['offsets']), 1):
        a = f"rpad('s{j:07d}',{q['width']},'x')"
        idval = hp.p.ID+43*(off+j)
        checks.append(f"count(*) FILTER (WHERE a={a})={m}")
        checks.append(f"count(*) FILTER (WHERE a={a} AND id={idval} AND tenant_id={j})=1")
    checks += [f"count(DISTINCT a)={d}",
               f"bool_and(tenant_id=CASE WHEN i={n} AND {q['extra']}=1 THEN {K+1} ELSE 1+(i-1)%{K} END)",
               f"bool_and(i<>{n} OR a=rpad('s0000900',{q['width']},'x'))"]
    ok = '\n    AND '.join(checks)
    return sql+rf"""
ANALYZE t(tenant_id);
WITH rows AS (SELECT t.*, ((id-{hp.p.ID})/43)::int AS i FROM t)
SELECT 1 / (({ok})::int) AS flip_ok FROM rows \gset
SELECT 1 / ((count(*)=3 AND bool_and(n_distinct=CASE attname
    WHEN 'a' THEN {d} WHEN 'tenant_id' THEN {q['actual']} ELSE -1 END))::int) AS ndv_ok
FROM pg_stats WHERE schemaname=current_schema() AND tablename='t'
    AND NOT inherited AND attname IN ('a','id','tenant_id') \gset
"""
