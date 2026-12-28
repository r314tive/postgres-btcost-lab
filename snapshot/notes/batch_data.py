"""Paired physical-prefix trials. No runner, server or session state.

Each old a and id occurs m times at the first ANALYZE. There are d old
groups, no nulls and no singletons then. The append grows three groups
to n, n and n+1 on each side. All other old groups stay at m. The extra
text and bigint keys each have frequency one and pair with a hot key.
Members of a pair differ only in the final ANALYZE. A text wider than
the statistics width cutoff need not have its true frequencies recorded.
"""

# block KiB, text bytes, tenants, m, d, n, partial overlap, tail interval,
# physical order of the append. Only every interval-th row leaves tenant 1.
DESIGN = (
    (8,   164,  23,   3, 4281, 7453,   31, 12, 'mixed'),
    (32,  612,  67,   3, 4493, 4391,  719, 24, 'packed'),
    (8,   396, 127,  17,  706, 6101, 2223, 16, 'head'),
    (32, 1248,  41,  17,  683, 4271,   91, 48, 'mixed'),
    (8,  1096,  97,  85,  151, 4103, 1847, 17, 'packed'),
    (32,  508, 191,  85,  167, 7681,  379, 17, 'head'),
    (8,   876,  29, 257,   47, 5573,  311, 54, 'mixed'),
    (32,  216, 313, 257,   53, 9547, 4993, 29, 'packed'),
)


def jobs():
    for b, w, k, m, d, n, partial, every, layout in DESIGN:
        for stale in (True, False):
            stage = 'stale' if stale else 'fresh'
            tag = f'b{b}-w{w}-k{k}-m{m}-n{n}-{layout}-{stage}'
            yield tag, dict(tag=tag, block=b, width=w, k=k, m=m, d=d, n=n,
                            partial=partial, every=every, layout=layout,
                            stale=stale, rows=m*d + 3*(n-m) + 2)


def _arguments(p):
    # name, text group, bigint group, exact number of matching TIDs
    singleton = p['d'] + 1
    return (('almost', 1, 1, p['n'] - 1),
            ('partial', 2, 2, p['partial']),
            ('one', 1, 2, 1),
            ('zero', 2, 1, 0),
            ('a_hot', 3, singleton, 1),
            ('i_hot', singleton, 3, 1),
            ('rare', 13, 13, p['m']))


def _text(g, w):
    return f"rpad('{76141+g:07d}',{w},'z')"


def _ident(g):
    return 812300 + 43*g


def keys(p):
    return {name: (f"{_text(a,p['width'])},{_ident(i)}", expected)
            for name, a, i, expected in _arguments(p)}


def fixture(p):
    w, k, m, d, n = (p[f] for f in ('width', 'k', 'm', 'd', 'n'))
    every, partial, rows = p['every'], p['partial'], p['rows']
    initial, extra = m*d, n-m
    assert 13 <= d and m < partial < n-1 and rows == initial + 3*extra + 2
    assert initial // every >= k-1 > 0 and rows <= 60000
    tenant = f"CASE WHEN r%{every}=0 THEN 2+(r/{every}-1)%{k-1} ELSE 1 END"
    text = f"rpad(lpad((76141+g)::text,7,'0'),{w},'z')"
    # One layout combines a clustered first part with a scattered tail.
    # Every old row precedes the append in all layouts.
    ordering = dict(mixed='hashint8((r+71521)::bigint),r',
                    packed='g,h,r',
                    head=f'CASE WHEN r<={initial+3*697} THEN g ELSE 100000 END,'
                         'hashint8((r+9323)::bigint),r')[p['layout']]
    tests = [f"count(*)={rows}", f"count(DISTINCT id)={d+1}",
             f"count(DISTINCT a)={d+1}", f"count(DISTINCT tenant_id)={k}",
             f"count(*) FILTER (WHERE tenant_id=1)={rows-rows//every}",
             f"min(octet_length(a))={w}", f"max(octet_length(a))={w}"]
    for g, count in ((1,n), (2,n), (3,n+1), (13,m), (d+1,1)):
        tests += [f"count(*) FILTER (WHERE a={_text(g,w)})={count}",
                  f"count(*) FILTER (WHERE id={_ident(g)})={count}"]
    for _, a, i, expected in _arguments(p):
        tests.append(f"count(*) FILTER (WHERE a={_text(a,w)} AND id={_ident(i)})={expected}")
    checks = '\n    AND '.join(tests)
    refresh = '' if p['stale'] else 'ANALYZE t;\n'
    columns = "'id','a'" if w <= 1020 else "'id'"
    # For every append step the three ids are a permutation:
    # (2,3,1) once, (1,2,3) partial-m times, then (1,3,2).
    return rf"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text)
    WITH (autovacuum_enabled=false,parallel_workers=0);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH seed_rows AS (
    SELECT r,1+(r-1)/{m} AS g FROM generate_series(1,{initial}) AS ids(r)
)
INSERT INTO t SELECT 812300+43*g,{tenant},{text},repeat('y',541)
    FROM seed_rows ORDER BY hashint8((r+983)::bigint),r;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
ALTER TABLE t ALTER COLUMN a SET STATISTICS 200,
              ALTER COLUMN id SET STATISTICS 200,
              ALTER COLUMN tenant_id SET STATISTICS 200;
ANALYZE t;
WITH groups0 AS (SELECT a,id,count(*) AS freq FROM t GROUP BY a,id)
SELECT 1 / ((count(*)={d} AND count(DISTINCT a)={d} AND count(DISTINCT id)={d}
    AND min(freq)={m} AND max(freq)={m})::int) AS initial_ok FROM groups0 \gset
SELECT 1 / ((count(*)={2 if w <= 1020 else 1})::int) AS estimate_ok FROM pg_stats
    WHERE schemaname='public' AND tablename='t' AND attname IN ({columns}) AND NOT inherited
      AND abs((CASE WHEN n_distinct<0 THEN -n_distinct*{initial} ELSE n_distinct END)-{d})<0.5 \gset
WITH incoming(r,g,h) AS (
    SELECT {initial}+3*(j-1)+lane, lane,
           CASE WHEN j=1 THEN 1+lane%3
                WHEN lane=1 OR j<={1+partial-m} THEN lane
                ELSE 5-lane END
    FROM generate_series(1,{extra}) AS steps(j)
    CROSS JOIN generate_series(1,3) AS lanes(lane)
    UNION ALL SELECT {rows-1},3,{d+1}
    UNION ALL SELECT {rows},{d+1},3
)
INSERT INTO t SELECT 812300+43*h,{tenant},{text},repeat('y',541)
    FROM incoming ORDER BY {ordering};
VACUUM (PARALLEL 0) t;
{refresh}SELECT 1 / (({checks})::int) AS data_ok FROM t \gset
SELECT 1 / ((pg_total_relation_size('t'::regclass)<100000000)::int) AS size_ok \gset
"""
