"""First and last TID samples with fixed marginal frequencies.

The two layouts in each pair have the same schema, argument list, table
size in rows and complete marginal frequency tables (even per tenant).
All four combinations of 8/32 KiB and dedup on/off are represented both
with a single tenant and with a skewed population of tenants.

The core consists of n two-row units. J = (11,11),(12,12) and S =
(11,12),(12,11), where tuples denote (text code, id code). Both supply
one TID for each side of the edge probe (11,11). The TIDs coincide in J
and differ in S. Extra copies of one off-diagonal cell produce a skew
without changing the intersection. In each pair the first head units
are identical in heap order. In the last tail units one member has only
J and the other only S. All four core cells belong to one tenant, so
within either index the filtered TIDs of the edge probe are in heap
order. head and tail each exceed a full leaf's physical TID capacity.
The SQL checks the actual edge order. The sample length and any tenant
chosen by the planner must still be checked in the caller's traces.

Changing the final units from S to J changes the true joint cardinality:
  signal:  +tail, since the middle is fixed.
  neutral: 0, since the middle has tail units and switches the other way.
  reverse: -tail, since the opposite switch affects 2*tail units.
The neutral comparison fixes the entire logical multiset. The other
comparisons intentionally change joint counts at fixed marginals.
ANALYZE is current in every case. Physical correlations may differ.

The full probe lives in the last tenant except for one decoy in tenant 1.
The spread probe has exactly half overlap separately in every tenant.
The zero probe has two nonempty inputs and no common TID. All data are
generated locally by SQL. Importing this module performs no I/O.
"""

FULL = 3029
UNIQUE = 1289
# block, width, k, lead, dedup, head, middle, tail, front, effect,
# signed extra rows (positive grows the text margin, negative grows id).
DESIGN = (
    (8,   96,   1, 1, False,  768,  8000, 7100, 'match', 'signal',      0),
    (8,  180,  31, 1, False,  888,  6000, 6000, 'split', 'neutral', 12524),
    (8,  396,   1, 1, True,  1580, 10200, 5100, 'mixed', 'reverse',-14699),
    (8,  282,  91, 3, True,  1690,  2800, 6800, 'match', 'signal', -16633),
    (32, 148,   1, 1, False, 1550,  8600, 8600, 'split', 'neutral',     0),
    (32, 204,  67, 5, False, 1692,  4300, 5700, 'mixed', 'signal',  20177),
    (32, 326,   1, 1, True,  5680, 12240, 6120, 'match', 'reverse',     0),
    (32, 342, 257, 1, True,  5720,  5810, 5810, 'split', 'neutral',     0),
)


def jobs():
    for b, w, k, lead, dedup, head, mid, tail, front, effect, skew in DESIGN:
        n = head + mid + tail
        spread = 4*k*((3500+4*k-1)//(4*k))
        rows = 2*n + abs(skew) + FULL + spread + UNIQUE
        assert rows <= 60000 and 1 <= lead <= k
        assert min(head, tail) > b*1024//(6 if dedup else 24)
        assert effect == 'signal' or mid == tail*(2 if effect == 'reverse' else 1)
        pair = f'b{b}-w{w}-k{k}-n{n}-{effect}'
        for layout in ('join_end', 'split_end'):
            tag = pair + '-' + layout
            yield tag, dict(tag=tag, pair=pair, layout=layout, block=b, stale=False,
                            width=w, k=k, lead=lead, dedup=dedup, n=n,
                            head=head, middle=mid, tail=tail, front=front,
                            effect=effect, skew=skew, spread=spread, rows=rows)


def _counts(p):
    head, mid = p['head'], p['middle']
    first = {'match': head, 'split': 0, 'mixed': head//3}[p['front']]
    joint_end = p['layout'] == 'join_end'
    middle = mid//2 if p['effect'] == 'signal' else (0 if joint_end else mid)
    joint = first + middle + (p['tail'] if joint_end else 0)
    return first, joint


def _a(code, width):
    return f"rpad('{code:07d}',{width},'e')"


def _id(code):
    return 971000 + 37*code


def _arguments(p):
    n, skew = p['n'], p['skew']
    _, joint = _counts(p)
    return (('edge', 11, 11, joint),
            ('left', 11, 12, n-joint+max(skew, 0)),
            ('right', 12, 11, n-joint+max(-skew, 0)),
            ('zero', 12, 33, 0),
            ('full', 33, 33, FULL),
            ('spread', 44, 44, p['spread']//4))


def keys(p):
    return {name: (f"{_a(a,p['width'])},{_id(i)}", expected)
            for name, a, i, expected in _arguments(p)}


def fixture(p):
    w, k, lead, n = (p[f] for f in ('width', 'k', 'lead', 'n'))
    head, mid, tail, skew = (p[f] for f in ('head', 'middle', 'tail', 'skew'))
    spread, rows = p['spread'], p['rows']
    first, joint = _counts(p)
    left, right = max(skew, 0), max(-skew, 0)
    end = int(p['layout'] == 'join_end')
    prefix = {'match': 'true', 'split': 'false', 'mixed': 'j%3=0'}[p['front']]
    front_test = prefix.replace('j', '((pos+1)/2)')
    center = 'j%2=0' if p['effect'] == 'signal' else ('false' if end else 'true')
    dedup = 'on' if p['dedup'] else 'off'
    extra0 = 2*n
    full0 = extra0 + abs(skew)
    spread0 = full0 + FULL
    rare0 = spread0 + spread
    assert n == head+mid+tail and rows == rare0+UNIQUE
    # Keep every pad serial attached to its logical cell for neutral
    # pairs. In join_end the two equal-sized cell ranges trade places.
    swap = p['effect'] == 'neutral' and end
    serial = (f'CASE WHEN r BETWEEN {2*head+1} AND {2*(head+mid)} THEN r+{2*tail} '
              f'WHEN r BETWEEN {2*(head+mid)+1} AND {2*n} THEN r-{2*tail} '
              'ELSE r END') if swap else 'r'
    offset = rows-2*n + (2*tail if swap else 0)
    checks = [f"count(*)={rows}", f"count(DISTINCT tenant_id)={k}",
              f"count(DISTINCT a)={5+UNIQUE}", f"count(DISTINCT id)={5+UNIQUE}",
              f"count(DISTINCT pad)={rows}",
              f"min(octet_length(a))={w}", f"max(octet_length(a))={w}",
              f"count(*) FILTER (WHERE a={_a(12,w)} AND id={_id(12)})={joint}",
              f"count(*) FILTER (WHERE id={_id(33)} AND tenant_id={k})={FULL-int(k>1)}",
              f"count(*) FILTER (WHERE id={_id(11)} AND tenant_id={lead})={n+right}"]
    for code, a_count, i_count in ((11, n+left, n+right), (12, n+right, n+left),
                                    (33, FULL, FULL), (44, spread//2, spread//2),
                                    (45, spread//2, spread//2)):
        checks += [f"count(*) FILTER (WHERE a={_a(code,w)})={a_count}",
                   f"count(*) FILTER (WHERE id={_id(code)})={i_count}"]
    for _, a, i, size in _arguments(p):
        checks.append(f"count(*) FILTER (WHERE a={_a(a,w)} AND id={_id(i)})={size}")
    check = '\n    AND '.join(checks)
    return rf"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text)
    WITH (autovacuum_enabled=false,parallel_workers=0);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH units AS (
    SELECT j, CASE WHEN j<={head} THEN {prefix}
                   WHEN j<={head+mid} THEN {center} ELSE {bool(end)} END AS aligned
    FROM generate_series(1,{n}) AS u(j)
), cells(r,phase,tenant,g,h) AS (
    SELECT 2*j-1+s,CASE WHEN j<={head} THEN 0 WHEN j>{head+mid} THEN 2 ELSE 1 END,
           {lead},11+s,CASE WHEN aligned THEN 11+s ELSE 12-s END
    FROM units CROSS JOIN generate_series(0,1) AS sides(s)
    UNION ALL SELECT {extra0}+i,1,{lead},{11 if skew>0 else 12},{12 if skew>0 else 11}
        FROM generate_series(1,{abs(skew)}) AS more(i)
    UNION ALL SELECT {full0}+i,1,CASE WHEN i=1 THEN 1 ELSE {k} END,33,33
        FROM generate_series(1,{FULL}) AS exact_rows(i)
    UNION ALL SELECT {spread0}+1+i,1,1+(i/4)%{k},44+i%2,44+(i/2)%2
        FROM generate_series(0,{spread-1}) AS distributed(i)
    UNION ALL SELECT {rare0}+i,1,1+(i-1)%{k},300000+i,300000+i
        FROM generate_series(1,{UNIQUE}) AS background(i)
)
INSERT INTO t SELECT 971000+37*h,tenant,rpad(lpad(g::text,7,'0'),{w},'e'),
                     rpad(lpad(({serial})::text,7,'0'),{564-w},'z')
    FROM cells ORDER BY phase,CASE WHEN phase=1 THEN hashint8((r+1583)::bigint) ELSE r END,r;
CREATE INDEX t_a ON t(a) WITH (deduplicate_items={dedup});
CREATE INDEX t_by_id ON t(tenant_id,id) WITH (deduplicate_items={dedup});
ALTER TABLE t ALTER COLUMN a SET STATISTICS 200,
              ALTER COLUMN id SET STATISTICS 200,
              ALTER COLUMN tenant_id SET STATISTICS 200;
VACUUM (ANALYZE, PARALLEL 0) t;
SELECT 1 / (({check})::int) AS data_ok FROM t \gset
WITH pieces AS (
    SELECT tenant_id,count(*) AS freq FROM t
    WHERE a={_a(44,w)} AND id={_id(44)} GROUP BY tenant_id
)
SELECT 1 / ((count(*)={k} AND min(freq)={spread//(4*k)}
    AND max(freq)={spread//(4*k)})::int) AS spread_ok FROM pieces \gset
WITH physical AS (
    SELECT row_number() OVER (ORDER BY ctid) AS pos, left(pad,7)::int AS r,
           a={_a(11,w)} AS by_a, id={_id(11)} AS by_i
    FROM t
)
SELECT 1 / ((bool_and(CASE WHEN pos<={2*head}
                           THEN r=pos AND by_a=(r%2=1) AND by_i=(r%2=CASE WHEN {front_test} THEN 1 ELSE 0 END)
                           WHEN pos>{rows-2*tail}
                           THEN r=pos-{offset} AND by_a=(r%2=1) AND by_i=(r%2={end})
                           ELSE true END)
    AND count(*) FILTER (WHERE pos<={2*head} AND by_a AND by_i)={first}
    AND count(*) FILTER (WHERE pos>{rows-2*tail} AND by_a AND by_i)={end*tail}
    AND count(*) FILTER (WHERE pos>{rows-2*tail} AND by_a)={tail}
    AND count(*) FILTER (WHERE pos>{rows-2*tail} AND by_i)={tail})::int) AS edges_ok
FROM physical \gset
SELECT 1 / ((pg_total_relation_size('t'::regclass)<83886080)::int) AS size_ok \gset
"""
