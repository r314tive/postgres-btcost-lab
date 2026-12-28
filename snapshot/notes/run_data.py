"""Runs observed at the front of a B-tree can reverse in the long tail.

Four designs x two statistics states x two heap orders. The pair key is
p['pair']. The two layouts use EXACTLY the same row generator. For each
j in [1,n] there are five lanes. A=11 is lane 1, I=20 is lane 2. In the
head one lane is contiguous and the other interleaved with three fillers.
The tail swaps the roles. The other member reverses both choices.

Each old row has serial r in [1,SEED]. New rows have the bijective serial
SEED + 5*(j-1) + lane. All four stored columns depend on r and the common
parameters only. The serial is recoverable from pad. Each SQL load checks
this bijection and exact values against the canonical relation, so logical
multiset identity holds without a checksum or a cross-database comparison.
"""

SEED = 6241
# block, width, k, most frequent tenant, interval, n, head, overlap divisor,
# deduplicate_items, one decoy K in tenant 1 (otherwise all K in tenant k).
DESIGN = (
    (8,  144,   7,  1,  2,  8191,  381,  19, False, False),
    (8,  604, 149, 13, 11,  6977, 1543,  61, True,  True),
    (32, 244, 263,  1,  4, 10091, 1469,   7, False, True),
    (32, 444,  37,  5,  7, 10667, 5333, 103, True,  False),
)


def jobs():
    for b, w, k, lead, interval, n, head, div, dedup, decoy in DESIGN:
        for stale in (True, False):
            stage = 'stale' if stale else 'fresh'
            pair = f'b{b}-w{w}-k{k}-n{n}-{stage}'
            for layout in ('a_head', 'i_head'):
                tag = pair + '-' + layout
                yield tag, dict(tag=tag, pair=pair, layout=layout, block=b,
                                width=w, k=k, lead=lead, interval=interval, n=n,
                                head=head, div=div, dedup=dedup, decoy=decoy,
                                rows=SEED+5*n, stale=stale)


def _arguments(p):
    n = p['n']
    partial = n // p['div']
    # name, text code, id code, exact result cardinality
    return (('zero', 11, 20, 0),
            ('partial', 11, 30, partial),
            ('almost', 11, 10, n-partial-1),
            ('hidden', 31, 30, n),
            ('a_hot', 11, 40, 1),
            ('i_hot', 41, 20, 1))


def _a(code, width):
    return f"rpad('{code:07d}',{width},'v')"


def _id(code):
    return 6500000 + 29*code


def keys(p):
    return {name: (f"{_a(a,p['width'])},{_id(i)}", count)
            for name, a, i, count in _arguments(p)}


def _relation(p):
    """Canonical SQL independent of layout and of the ANALYZE schedule."""
    w, n, k = p['width'], p['n'], p['k']
    lead, step, div = p['lead'], p['interval'], p['div']
    # The two filler lanes have long-tailed marginals. The reverse rank
    # for id makes their most frequent groups concentrate at opposite ends.
    return f"""WITH numbered AS (
    SELECT r,1 AS j,0 AS lane FROM generate_series(1,{SEED}) AS original(r)
    UNION ALL
    SELECT {SEED}+5*(j-1)+lane,j,lane
    FROM generate_series(1,{n}) AS appended(j)
    CROSS JOIN generate_series(1,5) AS lanes(lane)
), codes AS (
    SELECT r,j,lane,
        CASE lane WHEN 0 THEN 300000+r WHEN 1 THEN 11
             WHEN 2 THEN CASE WHEN j=1 THEN 41 ELSE 21 END
             WHEN 3 THEN 31
             ELSE 100*lane+floor(sqrt({n}::float8/j))::int END AS g,
        CASE lane WHEN 0 THEN 300000+r
             WHEN 1 THEN CASE WHEN j=1 THEN 40 WHEN j%{div}=0 THEN 30 ELSE 10 END
             WHEN 2 THEN 20 WHEN 3 THEN 30
             ELSE 100*lane+floor(sqrt({n}::float8/({n}+1-j)))::int END AS h
    FROM numbered
), canonical AS (
    SELECT r,j,lane,(6500000+29*h)::bigint AS id,
        CASE WHEN h=30 THEN CASE WHEN lane=3 AND j<={int(p['decoy'])} THEN 1 ELSE {k} END
             WHEN lane IN (1,2) THEN {lead}
             WHEN r%{step}=0 THEN 1+(r/{step}-1)%{k} ELSE {lead} END AS tenant_id,
        rpad(lpad(g::text,7,'0'),{w},'v') AS a,
        rpad(lpad(r::text,7,'0'),{824-w},'u') AS pad
    FROM codes
)"""


def fixture(p):
    w, n, k, head, rows = (p[f] for f in ('width', 'n', 'k', 'head', 'rows'))
    assert 1 <= p['lead'] < k and SEED//p['interval'] >= k
    assert 0 < head < n and SEED + 5*n == rows <= 60000
    assert p['layout'] in ('a_head', 'i_head')
    packed = 1 if p['layout'] == 'a_head' else 2
    dedup = 'on' if p['dedup'] else 'off'
    canonical = _relation(p)
    refresh = '' if p['stale'] else 'ANALYZE t;\n'
    hidden = n + n//p['div']
    tests = [f"count(*)={rows}", f"count(DISTINCT tenant_id)={k}",
             f"count(*) FILTER (WHERE a={_a(11,w)})={n}",
             f"count(*) FILTER (WHERE id={_id(20)})={n}",
             f"count(*) FILTER (WHERE id={_id(30)})={hidden}",
             f"count(*) FILTER (WHERE id={_id(30)} AND tenant_id={k})={hidden-int(p['decoy'])}",
             f"count(*) FILTER (WHERE id={_id(30)} AND tenant_id=1)={int(p['decoy'])}",
             f"count(*) FILTER (WHERE id={_id(40)})=1",
             f"count(*) FILTER (WHERE a={_a(41,w)})=1"]
    tests += [f"count(*) FILTER (WHERE a={_a(a,w)} AND id={_id(i)})={size}"
              for _, a, i, size in _arguments(p)]
    checks = '\n    AND '.join(tests)
    # All rows have the same size. This checks both ends of each physical
    # run using heap pages, independently of any planner instrumentation.
    return rf"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text)
    WITH (autovacuum_enabled=false,parallel_workers=0);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
{canonical}
INSERT INTO t SELECT id,tenant_id,a,pad FROM canonical WHERE lane=0
    ORDER BY hashint8((r+91939)::bigint),r;
CREATE INDEX t_a ON t(a) WITH (deduplicate_items={dedup});
CREATE INDEX t_by_id ON t(tenant_id,id) WITH (deduplicate_items={dedup});
ALTER TABLE t ALTER COLUMN a SET STATISTICS 200,
              ALTER COLUMN id SET STATISTICS 200,
              ALTER COLUMN tenant_id SET STATISTICS 200;
ANALYZE t;
{canonical}
INSERT INTO t SELECT id,tenant_id,a,pad FROM canonical WHERE lane>0
    ORDER BY j>{head},
             CASE WHEN lane=(CASE WHEN j<={head} THEN {packed} ELSE {3-packed} END)
                  THEN 0 ELSE 1 END,j,lane;
VACUUM (PARALLEL 0) t;
{refresh}SELECT 1 / (({checks})::int) AS data_ok FROM t \gset
SELECT 1 / ((count(*)=1)::int) AS mcv_ok FROM pg_stats
    WHERE schemaname='public' AND tablename='t' AND attname='tenant_id'
      AND NOT inherited AND (most_common_vals::text::int[])[1]={p['lead']} \gset
{canonical}
SELECT 1 / ((count(*)={rows} AND count(DISTINCT c.r)={rows}
    AND bool_and(ROW(c.id,c.tenant_id,c.a,c.pad)
        IS NOT DISTINCT FROM ROW(t.id,t.tenant_id,t.a,t.pad)))::int) AS identity_ok
FROM canonical c JOIN t ON left(t.pad,7)::int=c.r \gset
WITH physical AS (
    SELECT left(pad,7)::int-{SEED}-1 AS z,
           split_part(substr(ctid::text,2),',',1)::int AS blk
    FROM t WHERE left(pad,7)::int>{SEED}
), footprint AS (
    SELECT z/5<{head} AS front, 1+z%5 AS lane, count(DISTINCT blk) AS pages
    FROM physical WHERE z%5 IN (0,1) GROUP BY 1,2
)
SELECT 1 / ((count(*)=2 AND bool_and(s.pages > 2*d.pages))::int) AS layout_ok
FROM footprint d JOIN footprint s ON d.front=s.front AND d.lane<>s.lane
WHERE d.lane=CASE WHEN d.front THEN {packed} ELSE {3-packed} END \gset
SELECT 1 / ((pg_total_relation_size('t'::regclass)<90000000)::int) AS size_ok \gset
"""
