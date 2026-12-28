"""Independent regular groups for checking skip-scan recurrences.

G is the exact number of rows per tenant. Rank r is zero-based in the
first tenant. The target id lies at its actual position r there and at
insertion position r in each following tenant. Therefore t*G+r is the
zero-based insertion position for tenant t+1 in B-tree order.

The design is fixed without reference to measured counters. It covers
multiple exact periodic realignments, long non-repeating stretches,
G=L, G=2L, the neighbours of 2L, and N=1 mod L on both block sizes.
Keep the observed rightmost leaf size, which a bulk build may leave
different from the regular stride L.
"""
import random
import re
import sys

if __package__:
    from . import jointleaf_period as period
else:
    import jointleaf_period as period

rbase = period.a.r
d = period.d
t = period.t
NAMES = ['base', 'btmeter']

# Block KiB -> (full leaf size L, a width, (G,K) pairs).
DESIGN = {
    8: (261, 156, (
        (105, 73), (174, 55), (252, 61), (261, 43), (262, 57),
        (319, 47), (388, 37), (521, 41), (523, 53), (626, 67))),
    32: (1051, 172, (
        (421, 47), (701, 43), (1050, 29), (1054, 26), (1378, 45),
        (1577, 33), (2101, 25), (2102, 19), (2103, 24), (2522, 21))),
}


def ranks(L, G, K):
    """Include the ends, direct leaf boundaries and off-boundary controls."""
    want = 12 if G > 2*L else 10
    kept = {0, 1, G-2, G-1}
    for edge in range(L, G, L):
        kept.update(r for r in (edge-1, edge, edge+1) if r < G)
    # Also sample a rank whose insertion point in a later tenant is a
    # leaf boundary. Maximise separation from the already selected ranks.
    edges = {r for j in range(K) for r in range((-j*G) % L, G, L)}
    far = lambda r: (min(abs(r-x) for x in kept), -r)
    if edges - kept:
        edge = max(edges - kept, key=far)
        for r in (edge, edge-1, edge+1):
            if len(kept) < want-1 and 0 <= r < G:
                kept.add(r)
    while len(kept) < want:
        kept.add(max(set(range(G)) - edges - kept, key=far))
    assert len(kept) == want and kept - edges
    return sorted(kept)


def jobs():
    for block, (L, width, pairs) in DESIGN.items():
        for G, K in pairs:
            assert 2*L <= 5*G <= 12*L
            rr = ranks(L, G, K)
            tag = f'hold-b{block}-k{K}-g{G}'
            order = NAMES.copy()
            random.Random(tag).shuffle(order)
            q = dict(tag=tag, k=K, initial=4*K, n=K*G, width=width,
                     block=block, layout='fan', arms=['i'], sizes=[310]*len(rr),
                     hook=d.c.LIB, hook_build=d.c.BUILD, L=L, per=G, ranks=rr,
                     offsets=[K*r-j for j, r in enumerate(rr)])
            yield tag, dict(rbase.p.v.params(q, 'phase_hold'), order=order,
                            reps=3, meter=d.PLUGIN[str(block)])


def target_ids(q):
    ids = [3100000019 + 43*(1+q['k']*r) for r in q['ranks']]
    assert ids == [3100000019 + 43*(j+off) for j, off in enumerate(q['offsets'], 1)]
    assert len(set(ids)) == len(ids) == len(q['sizes'])
    assert all(0 <= r < q['per'] for r in q['ranks'])
    return ids


def fixture(q):
    ids = target_ids(q)
    # The original fixture supplies eight probes plus 302 other matches.
    # Keep the total A cardinality at 310 for the larger lists here.
    sql = rbase.fixture(q)
    old = '<=302) THEN'
    assert sql.count(old) == 1
    sql = sql.replace(old, f'<={310-len(ids)}) THEN')
    return sql + rf"""SELECT 1 / ((count(*)={len(ids)} AND bool_and(tenant_id=1
    AND a=rpad('s0000001',{q['width']},'x')))::int) AS targets_ok
    FROM t WHERE id IN ({','.join(map(str, ids))}) \gset
SELECT 1 / ((count(*)={q['k']} AND min(n)={q['per']} AND max(n)={q['per']})::int)
    AS regular_ok FROM (SELECT tenant_id,count(*) AS n FROM t GROUP BY tenant_id) g \gset
"""


def render(q):
    load, probe, labels = d.render1(q, fixture(q))
    args = [f"rpad('s0000001',{q['width']},'x'),{v}" for v in target_ids(q)]
    # Replace the complete argument pair once. An emitted id can never be
    # mistaken for a second input literal, even when K is very small.
    bindings = {d.s.bind(q, j): arg for j, arg in enumerate(args, 1)}
    pattern = '|'.join(map(re.escape, bindings))
    probe, changed = re.subn(pattern, lambda m: bindings[m[0]], probe)
    assert changed == (1+q['reps'])*len(args) == len(labels)//2
    lines = (line for line in probe.splitlines() if line.startswith('EXPLAIN'))
    for line, (arm, j, _, meter) in zip(lines, labels[::2], strict=True):
        assert arm == 'i' and meter == 0
        assert line.endswith('EXECUTE probe('+args[j-1]+');')
    return load, probe, labels


def check(x):
    """Check page geometry and the actual argument in every plan."""
    q, aux = x['params'], x['aux']
    G, L, ids = q['per'], q['L'], target_ids(q)
    assert aux['actual'] == q['k']
    at = 0
    for j, (_, _, first, last, count, runs) in enumerate(aux['leaves']):
        if j+1 < len(aux['leaves']):
            assert count == L
        assert count > 0 and first == 1 + at//G
        at += count
        assert last == 1 + (at-1)//G and runs == last-first+1
    assert at == G*q['k'] == q['n']
    for part in x['parts']:
        for (_, j, _, meter), doc in zip(x['labels'], part['plans'], strict=True):
            if meter:
                continue
            scan, = [u for u in t.nodes(doc['Plan']) if u.get('Index Name') == 't_by_id']
            actual = re.findall(r'(?<!\d)\d{10,}(?!\d)', scan['Index Cond'])
            assert actual == [str(ids[j-1])], (q['tag'], j, actual)


def cases():
    for tag, x in t.cases('phase_hold', jobs, render):
        check(x)
        yield tag, x, d.observe(x)


def series(xs):
    """tag, L, K, G, r, F, S, leaves visited, buffers at the plan root."""
    for tag, x, z in xs:
        q = x['params']
        for j, r in enumerate(q['ranks'], 1):
            u = z['btmeter', 'i', j][0]
            yield (tag, q['L'], q['k'], q['per'], r, u['forced2'],
                   u['search'], u['pages'], u['b'])


if __name__ == '__main__':
    if '--guest' in sys.argv:
        t.guest(jobs, render, d.AUX)
    else:
        print('tag L K G r F S pages B')
        for row in series(cases()):
            print(*row)
