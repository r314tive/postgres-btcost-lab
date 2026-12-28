"""Blind tail-size fixtures for the cost of planning vs plan reuse.

In each pair, the same z identifies the same heap position, tenant, pad
and membership in every predicate. Only background rows change. On one
axis, every background value occurs once. On the other, 24, 57, 96 or
150 distinct values repeat. The two axes swap roles between pair members.

The restricted backgrounds have known frequency spectra, given here as
(number of distinct codes) x (rows per code).
  1. 24 x 762
  2. 19 x 170, 19 x 340, 19 x 680
  3. 96 x 47
  4. 50 x 102, 50 x 204, 50 x 408
These are population counts. ANALYZE decides which values enter its MCV
list. No assumptions about the optimizer's MCV membership enter the checks.

Left and right each constrain a tiny input (1 to 13 rows) and a larger
one. The mid inputs cover 3-9% of each population, with 17, 123, 901
and 1 matching rows respectively. Empty has four different constructions.
The caller chooses history, warmup and plan_cache_mode.
"""

# block KiB, text bytes, pad bytes, tenants, tenant stride, dedup,
# heap fillfactor, n, placement, empty case, then counts for
# (left, right, bulk, smaller domain, disjoint text, disjoint id,
#  mid text, mid id, mid intersection, restricted frequency weights).
DESIGN = (
    (8,   40, 148,  1, 1, True,  91, 65777, 'blocks', 'miss_i',
     (1,  2, 41783,  24,    0,    0, 3013, 2707,  17, (1,))),
    (32, 320, 116, 11, 2, False, 93, 64092, 'stripes', 'cross',
     (5,  1, 35311,  57,    0,    0, 2011, 4277, 123, (1,2,4))),
    (8,  168, 196, 37, 5, False, 96, 80217, 'rotate', 'miss_a',
     (2, 13, 70231,  96,    0,    0, 3587, 2773, 901, (1,))),
    (32, 256, 272,  6, 7, True,  90, 58353, 'local', 'disjoint',
     (9,  4,  5783, 150, 4397, 3521, 5227, 3713,   1, (1,2,4))),
)


def jobs():
    """Eight JSON-safe jobs. 'n' is total rows, 'pair' is 1-based."""
    for pair, row in enumerate(DESIGN, 1):
        block, w, pad, k, stride, dedup, ff, n, layout, empty, _ = row
        for variant in ('a_rich', 'i_rich'):
            tag = f'tailfresh{pair:02d}-b{block}-w{w}-k{k}-n{n}-{variant}'
            yield tag, dict(tag=tag, pair=pair, block=block, width=w, pad=pad,
                            k=k, stride=stride, dedup=dedup, fillfactor=ff,
                            n=n, rows=n, layout=layout, empty=empty,
                            variant=variant, stale=False, residency='unknown')


def _population(q):
    row = DESIGN[q['pair'] - 1]
    assert row[:-1] == tuple(q[f] for f in ('block', 'width', 'pad', 'k',
        'stride', 'dedup', 'fillfactor', 'n', 'layout', 'empty'))
    left, right, bulk, narrow, x, y, ma, mi, joint, weights = row[-1]
    n = q['n']
    tail = n - left - right - bulk - x - y - ma - mi + joint
    assert 0 < narrow < tail and (x > 0) == (y > 0) == (q['empty'] == 'disjoint')
    assert 3*n <= 100*min(ma,mi) and 100*max(ma,mi) <= 10*n
    assert 0 < joint < min(ma,mi)
    assert 24 <= narrow <= 150 and narrow % len(weights) == 0
    assert tail % (narrow // len(weights) * sum(weights)) == 0
    domains = {'a_rich': (tail, narrow), 'i_rich': (narrow, tail)}
    da, di = domains[q['variant']]
    # Each entry gives the text code, id code and number of rows. The
    # background (0,0) expands into codes >= 20000, never bound by keys().
    cells = ((101,17,left), (17,101,right), (203,17,x), (17,203,y),
             (307,307,joint), (307,509,ma-joint), (509,307,mi-joint),
             (0,0,tail), (17,17,bulk))
    return cells, da, di


def _probes(q):
    # cross combines two present rare values; disjoint combines two
    # populated intermediate groups. 907 is absent on both columns.
    empty = {'cross': (101,101), 'miss_a': (907,17),
             'miss_i': (17,907), 'disjoint': (203,203)}[q['empty']]
    return {'left': (101,17), 'right': (17,101), 'bulk': (17,17), 'empty': empty,
            'mid': (307,307)}


def _text(q, g):
    return f"rpad('s{g:07d}',{q['width']},'x')"


def _id(h):
    return 3100000019 + 43*h


def keys(q):
    """name -> (two SQL arguments for EXECUTE probe(text,bigint), rows)."""
    cells, _, _ = _population(q)
    return {name: (f"{_text(q,a)},{_id(i)}",
                   sum(z for g,h,z in cells if g == a and h == i))
            for name,(a,i) in _probes(q).items()}


def _background(q, cells, da, di):
    """Emit the two background code expressions and one frequency check."""
    weights = DESIGN[q['pair'] - 1][-1][-1]
    narrow, tail = sorted((da, di))
    group = narrow // len(weights)
    period = group * sum(weights)
    # A cycle consists of bands of 'group' distinct codes. Each band is
    # visited exactly as often as its weight. The last cycle is complete.
    if weights == (1,):
        limited = f'j%{narrow}'
    else:
        assert weights == (1,2,4)
        limited = (f'j%{group} + CASE WHEN j%{period}<{group} THEN 0 '
                   f'WHEN j%{period}<{3*group} THEN {group} ELSE {2*group} END')
    if da == narrow:
        a, i, column, index = limited, 'j', 'a', 0
        literal = lambda g: _text(q,g)
    else:
        a, i, column, index = 'j', limited, 'id', 1
        literal = lambda g: str(_id(g))
    explicit = sorted({cell[index] for cell in cells if cell[index]})
    excluded = ','.join(map(literal, explicit))
    checks = [f'count(*)={narrow}', f'sum(freq)={tail}']
    for w in weights:
        checks.append(f'count(*) FILTER (WHERE freq={w*(tail//period)})={group}')
    check = ' AND '.join(checks)
    sql = rf"""SELECT 1 / (({check})::int) AS tail_ok
    FROM (SELECT count(*) AS freq FROM public.t
          WHERE {column} NOT IN ({excluded}) GROUP BY {column}) AS counts \gset"""
    return a, i, sql


def fixture(q):
    cells, da, di = _population(q)
    n, w, pad, k, stride = (q[f] for f in ('n', 'width', 'pad', 'k', 'stride'))
    assert n == q['rows'] and n <= 105000 and n//stride >= k
    # Serial z is unique, zero-based and independent of both domain sizes.
    # Neither the tenant assignment nor any ordering clause depends on a
    # text or id value that differs between members of a pair.
    start, values = 0, []
    for g, h, count in cells:
        if count:
            values.append(f'({start},{count},{g},{h})')
        start += count
    assert start == n
    values = ',\n       '.join(values)
    permutation = {
        'blocks': 'hashint8((z/43+173171)::bigint),z DESC',
        'stripes': 'z%157,tenant,z DESC',
        'rotate': f'(z::bigint*2267+5683)%{n},z',
        'local': 'tenant,hashint8((z/83+9211)::bigint),z'
    }[q['layout']]
    a_code, i_code, tail_check = _background(q, cells, da, di)
    dedup = 'on' if q['dedup'] else 'off'
    adist = da + len({g for g,_,c in cells if g and c})
    idist = di + len({h for _,h,c in cells if h and c})
    checks = [f'count(*)={n}', f'count(DISTINCT a)={adist}',
              f'count(DISTINCT id)={idist}', f'count(DISTINCT tenant_id)={k}',
              f'bool_and(octet_length(a)={w} AND octet_length(pad)={pad})']
    for name, (a, i) in _probes(q).items():
        aa, ii = f"a={_text(q,a)}", f"id={_id(i)}"
        checks += [f"count(*) FILTER (WHERE {aa})={sum(c for g,h,c in cells if g==a)}",
                   f"count(*) FILTER (WHERE {ii})={sum(c for g,h,c in cells if h==i)}",
                   f"count(*) FILTER (WHERE {aa} AND {ii})={keys(q)[name][1]}"]
    check = '\n    AND '.join(dict.fromkeys(checks))
    # Statistics target 350 makes the standard sample target >= n. All
    # equality keys are inline and below the width cutoff. Verify the
    # resulting distinct counts in either absolute or fractional form.
    return rf"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
CREATE TABLE public.t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text)
    WITH (autovacuum_enabled=false,parallel_workers=0,fillfactor={q['fillfactor']});
ALTER TABLE public.t ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH cells(first_z,amount,ag,ig) AS (
    VALUES {values}
), labels AS (
    SELECT first_z+j AS z, CASE WHEN ag=0 THEN 20000+({a_code}) ELSE ag END AS g,
           CASE WHEN ig=0 THEN 20000+({i_code}) ELSE ig END AS h
    FROM cells CROSS JOIN LATERAL generate_series(0,amount-1) AS s(j)
), population AS (
    SELECT z,g,h, CASE WHEN z%{stride}=0 THEN 1+(z/{stride})%{k} ELSE {k} END AS tenant
    FROM labels
)
INSERT INTO public.t SELECT 3100000019::bigint+43*h,tenant,
       rpad('s'||lpad(g::text,7,'0'),{w},'x'),rpad(lpad(z::text,8,'0'),{pad},'p')
    FROM population ORDER BY {permutation};
CREATE INDEX t_a ON public.t(a) WITH (deduplicate_items={dedup});
CREATE INDEX t_by_id ON public.t(tenant_id,id) WITH (deduplicate_items={dedup});
SELECT 1 / (({check})::int) AS data_ok FROM public.t \gset
{tail_check}
ALTER TABLE public.t ALTER COLUMN a SET STATISTICS 350,
                     ALTER COLUMN id SET STATISTICS 350,
                     ALTER COLUMN tenant_id SET STATISTICS 350;
VACUUM (ANALYZE, PARALLEL 0) public.t;
SELECT 1 / ((count(*)=3 AND bool_and(null_frac=0 AND
    abs((CASE WHEN n_distinct<0 THEN -n_distinct*{n} ELSE n_distinct END)
        - CASE attname WHEN 'a' THEN {adist} WHEN 'id' THEN {idist} ELSE {k} END)<0.5))::int)
    AS stats_ok FROM pg_stats WHERE schemaname='public' AND tablename='t'
    AND NOT inherited AND attname IN ('a','id','tenant_id') \gset
SELECT 1 / ((pg_table_size('public.t'::regclass)<=47185920
    AND pg_total_relation_size('public.t_a'::regclass)<=29360128
    AND pg_total_relation_size('public.t_by_id'::regclass)<=29360128)::int) AS size_ok \gset
"""
