"""Ten fixed wide-key fixtures. Standard library only, no server side effects.

The I predicate finds exactly six rows on each table. Its literal is the
same for all six bindings. Rank means order within a in the heap, never a
promise that a particular executor path will return rows in this order.
"""
ID = 12345
WIDTH = 985
# Block, rows, old a groups, tenants, edge, medium, layout, answer ranks.
# The four pattern letters apply to pair, edge, mid, bulk respectively.
DESIGN = (
    (8, 13427,  5,    1,  3,   47, 'runs',   'flnt'),
    (8, 16913, 31,   17,  8,  281, 'stripe', 'lfbl'),
    (8, 19453,  9,   63, 15,  971, 'runs',   'bnmb'),
    (8, 22427, 13,  181, 32,  429, 'stripe', 'nbtn'),
    (8, 17983,  3,  941, 63, 1511, 'runs',   'fznz'),
    (32,15133, 22,    2,  4,   97, 'stripe', 'lntf'),
    (32,20959,  4,   11,  7,  163, 'runs',   'fbnb'),
    (32,23491,  7,   31, 16,  379, 'stripe', 'bmzn'),
    (32,18839, 27,   89, 31,  589, 'runs',   'ntml'),
    (32,25819, 15, 1561, 64, 1081, 'stripe', 'blnz'),
)


def jobs():
    for j, (b, n, d, k, edge, med, layout, pattern) in enumerate(DESIGN):
        assert n > 12400 and k < n//4 < ID
        tag = f'budget-b{b}-k{k}'
        p = dict(family='wide', n=n, distinct=d, seed=(214727+101*j)/1000000,
                 width=WIDTH, layout='sorted', stats='stale', mode='custom',
                 rpc=4, vacuum=False, extra=True)
        q = dict(tag=tag, p=p, block=b, tenants=k, reps=5, hot=0, plate='budget',
                 edge=edge, medium=med, placement=layout, pattern=pattern)
        yield tag, q


def groups(q):
    """Public ground truth, in args() order: name, m_a, 1-based hit ranks."""
    n = q['p']['n']
    a, b = q['edge'], q['medium']
    sizes = [0, 1, 2, a, b, n-n//4-3-a-b]
    assert sizes == sorted(set(sizes))
    names = ('absent', 'single', 'pair', 'edge', 'mid', 'bulk')
    out = []
    for name, m, code in zip(names, sizes, 'nf'+q['pattern']):
        hit = {'n': [], 'f': [1], 'l': [m], 'm': [m//2+1], 'b': [1,m],
               'z': [m-1,m], 't': [1,m//2+1,m]}[code]
        assert sorted(set(hit)) == hit and all(1 <= i <= m for i in hit)
        out.append((name, m, hit))
    assert len(out) == 6 and sum(len(h) for _,_,h in out) == 6
    return out


def args(q):
    return [(name, name.ljust(WIDTH, 'x'), ID, len(hit)) for name, _, hit in groups(q)]


def load(q):
    p, k = q['p'], q['tenants']
    n, d = p['n'], p['distinct']
    n0 = n//4
    assert p['width'] == WIDTH and p['extra'] and p['mode'] == 'custom'
    values = ',\n    '.join(
        f"('{name}', {m}, ARRAY[{','.join(map(str, hit))}]::int[])"
        for name, m, hit in groups(q))
    order = {'runs': 'grp,j', 'stripe': f'((j-1)::bigint*{n}/m),grp,j'}[q['placement']]
    # Keep the original text payload and old row distribution from prefix_alias.
    # The i=12345 remap prevents an accidental seventh copy of the test id.
    # Qualify the sort: unqualified i binds to the CASE output with ELSE i.
    return rf"""SET random_page_cost = 4;
SET plan_cache_mode = force_custom_plan;
CREATE TABLE t (id bigint, tenant_id int, a text, b text, c text) WITH (autovacuum_enabled = false);
ALTER TABLE t ALTER a SET STORAGE PLAIN, ALTER b SET STORAGE PLAIN, ALTER c SET STORAGE PLAIN;
CREATE UNIQUE INDEX t_u ON t (a, b, c);
CREATE INDEX t_x ON t (tenant_id, a);
CREATE INDEX t_a ON t (a);
CREATE INDEX t_by_id ON t (tenant_id, id);
INSERT INTO t
SELECT i,1+(i-1)%{k}, rpad('old'||(i%{d})::text,985,'x'),
       'B'||(i%97)||repeat(md5('b'||(i%97)::text),21),repeat(md5('c'||i::text),21)
FROM generate_series(1,{n0}) AS keys(i) ORDER BY i;
ANALYZE t;
WITH labels(grp,m,hits) AS (VALUES
    {values}
), expanded AS (
    SELECT grp,m,hits,j FROM labels CROSS JOIN LATERAL generate_series(1,m) AS g(j)
), numbered AS (
    SELECT grp,hits,j,{n0}+row_number() OVER (ORDER BY {order})::int AS i FROM expanded
)
INSERT INTO t
SELECT CASE WHEN j=ANY(hits) THEN {ID} WHEN i={ID} THEN {n+1} ELSE i END,
       1+(i-1)%{k}, rpad(grp,985,'x'),
       'B'||(i%97)||repeat(md5('b'||(i%97)::text),21),repeat(md5('c'||i::text),21)
FROM numbered ORDER BY numbered.i;

SELECT 1 / ((count(*)={n} AND count(DISTINCT id)={n-5}
    AND count(DISTINCT tenant_id)={k} AND count(*) FILTER (WHERE id={ID})=6
    AND bool_and(octet_length(a)=985))::int) AS population_ok FROM t \gset
SELECT 1 / ((n_distinct={d} AND cardinality(most_common_freqs)={d})::int) AS prior_ok
FROM pg_stats WHERE schemaname=current_schema() AND tablename='t' AND attname='a' AND NOT inherited \gset
WITH expected(grp,m,hits) AS (VALUES
    {values}
), ranked AS (
    SELECT rtrim(a,'x') AS grp, id, row_number() OVER
      (PARTITION BY rtrim(a,'x') ORDER BY ctid)::int AS j
    FROM t WHERE left(a,3)<>'old'
), observed AS (
    SELECT grp,count(*) AS observed_m,
           array_agg(j ORDER BY j) FILTER (WHERE id={ID}) AS observed_hits
    FROM ranked GROUP BY grp
)
SELECT 1 / (bool_and(m=coalesce(observed_m,0)
    AND hits=coalesce(observed_hits,ARRAY[]::int[]))::int) AS ranks_ok
FROM expected LEFT JOIN observed USING(grp) \gset
"""
