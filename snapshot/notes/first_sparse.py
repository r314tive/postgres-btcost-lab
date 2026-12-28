"""Paired changes to leaf occupancy with the same live id and heap order.

Each original cycle has five L-row leaves in index order T,T,U,U,V.
For each of 2L slots there are two consecutive ids. One goes to T, the
other to U. The first and last pairs of each L-slot page are invariant.
Deleting the odd partner of every interior pair leaves two or L rows per
T/U page and L rows on V. Both T and U retain L+2 rows. The permutation
of live interiors therefore preserves tenant totals and boundary keys.
"""
from itertools import accumulate

if __package__:
    from . import quota_result as v
else:
    import quota_result as v


def stream():
    for b, L, m, w in ((8, 261, 15, 144), (8, 261, 30, 116),
                       (32, 1051, 10, 160), (32, 1051, 20, 124)):
        for loc in ('wide', 'thin'):
            tag = f'sparse-b{b}-m{m}-{loc}'
            q = dict(tag=tag, block=b, L=L, m=m, width=w, k=19, initial=76,
                     layout=loc, n=L+m*(3*L+4), offsets=[0]*8, arms=v.p.ARM.copy(),
                     sizes=[19, 48, 103, 166, 327, 589, 1161, 2835],
                     hook=v.c.LIB, hook_build=v.c.BUILD)
            yield tag, v.params(q, 'sparse')


def fixture(q):
    """Keep 4*19 legacy tenant statistics and both standard lab hooks."""
    L, m, width = q['L'], q['m'], q['width']
    full, actual = (5*m+1)*L, 3*m+1
    assert q['n'] == full - 2*m*(L-2) and q['k'] == 19
    assert sum(q['sizes']) < q['n'] and q['offsets'] == [0]*8
    page = {'wide': 0, 'thin': 1}[q['layout']]
    # First eight live rows are the probe hits. Fill each remaining
    # marginal from live positions 9 onward. Deleted rows all get code 900.
    stops = accumulate(n-1 for n in q['sizes'])
    choices = ' '.join(f'WHEN pos<={8+end} THEN {j}' for j, end in enumerate(stops, 1))
    template = v.fixture(dict(q, layout='fan'))
    before, _, suffix = template.partition('WITH extra AS (')
    assert before == v.s.init(q)
    marker = 'ANALYZE t(a,id);'
    assert suffix.count(marker) == 1
    tail = marker + suffix.split(marker, 1)[1]
    assert tail.count('count(DISTINCT tenant_id)=19') == 1
    tail = tail.replace('count(DISTINCT tenant_id)=19', f'count(DISTINCT tenant_id)={actual}')
    insert = rf"""DELETE FROM t;
VACUUM (PARALLEL 0) t;
WITH raw AS (
    SELECT i, greatest(i-{L}-1,0) AS u FROM generate_series(1,{full}) g(i)
), cells AS (
    SELECT i, 2+3*(u/{5*L}) AS t0, u%{5*L} AS w FROM raw
), mapped AS (
    SELECT i,
        CASE WHEN i<={L} THEN 1
             WHEN w>={4*L} THEN t0+2
             WHEN (w/2)%{L} IN (0,{L-1}) THEN t0+w%2
             WHEN (w/2)/{L}={page} THEN t0+w%2
             ELSE t0+1-w%2 END AS tenant,
        (i>{L} AND w<{4*L} AND w%2=1 AND (w/2)%{L} NOT IN (0,{L-1})) AS gone
    FROM cells
), numbered AS (
    SELECT i,tenant,gone,row_number() OVER (PARTITION BY gone ORDER BY i) AS pos
    FROM mapped
)
INSERT INTO t SELECT 3100000019::bigint+43*i, tenant,
    rpad('s'||lpad((CASE WHEN gone THEN 900 WHEN i<=8 THEN i {choices}
           ELSE 900 END)::text,7,'0'),{width},'x'),
    repeat(CASE WHEN gone THEN 'd' ELSE 'z' END,140)
    FROM numbered ORDER BY hashint4(i+147),i;
SELECT 1 / ((sum(n)={full} AND count(*)={actual}
    AND bool_and(n=CASE WHEN tenant_id%3=1 THEN {L} ELSE {2*L} END))::int)
    AS filled_ok FROM (SELECT tenant_id,count(*) AS n FROM t GROUP BY tenant_id) g \gset
REINDEX TABLE t;
DELETE FROM t WHERE pad=repeat('d',140);
VACUUM (INDEX_CLEANUP ON, DISABLE_PAGE_SKIPPING ON, PARALLEL 0) t;
"""
    checks = ["bool_and(pad=repeat('z',140))"]
    for key, n in enumerate(q['sizes'], 1):
        test = f"a=rpad('s{key:07d}',{width},'x')"
        checks.append(f'count(*) FILTER (WHERE {test})={n}')
        checks.append(f'count(*) FILTER (WHERE {test} AND tenant_id=1 AND id={3100000019+43*key})=1')
    conditions = '\n    AND '.join(checks)
    return before + insert + tail + rf"""SELECT 1 / (({conditions})::int)
    AS targets_ok FROM t \gset
SELECT 1 / ((min(tenant_id)=1 AND max(tenant_id)={actual} AND count(*)={actual}
    AND bool_and(n=CASE WHEN tenant_id%3=1 THEN {L} ELSE {L+2} END))::int)
    AS survived_ok FROM (SELECT tenant_id,count(*) AS n FROM t GROUP BY tenant_id) g \gset
"""
