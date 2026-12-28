"""Blind follow-up fixtures for the cost of planning versus reusing a plan.

Each pair changes only the number of unqueried distinct values on either
axis. Tenant, placement, predicate memberships and payloads stay fixed.
The a_rich background uses unique text and a small set of id values.
The i_rich background reverses these domain sizes. The indexes need
not occupy identical space, especially with deduplication.

Across the four designs we preserve the four original query result sizes
and marginal counts from reuse_data, changing n, widths, layout and skew.
The fifth query, mid, only consumes rows outside all four original probes.
Its inputs each cover 3-10% of the table and overlap on 1 to 23 rows.
The bulk result covers about 12%, 92%, 84% or 75% of each design.

Each history should PREPARE independently. Query names do not specify
execution order or frequency. The harness controls cache mode and warming.
"""

# block KiB, text bytes, pad bytes, tenants, tenant stride, dedup,
# heap fillfactor, n, placement, empty case, then counts for
# (left, right, bulk, smaller domain, disjoint text, disjoint id,
#  mid text, mid id, mid intersection).
DESIGN = (
    (32, 100, 180,  8, 2, False, 81, 92173, 'interleave', 'cross',
     (1, 1, 10806, 47,    0,    0, 8167, 4319, 13)),
    (8,  216, 156,  1, 1, True,  94, 84977, 'tiles', 'miss_a',
     (2, 1, 78067,  7,    0,    0, 2813, 3029,  1)),
    (32, 752, 188, 59, 5, True,  92, 30749, 'zigzag', 'miss_i',
     (1, 3, 25886, 13,    0,    0, 2879, 1463, 23)),
    (8,  576, 340,  9, 4, False, 89, 30019, 'shards', 'disjoint',
     (7, 5, 22608,  5, 2101, 3029,  911,  957,  8)),
)


def jobs():
    """Eight JSON-safe jobs. 'n' is total rows, 'pair' is 1-based."""
    for pair, row in enumerate(DESIGN, 1):
        block, w, pad, k, stride, dedup, ff, n, layout, empty, _ = row
        for variant in ('a_rich', 'i_rich'):
            tag = f'freshreuse{pair:02d}-b{block}-w{w}-k{k}-n{n}-{variant}'
            yield tag, dict(tag=tag, pair=pair, block=block, width=w, pad=pad,
                            k=k, stride=stride, dedup=dedup, fillfactor=ff,
                            n=n, rows=n, layout=layout, empty=empty,
                            variant=variant, stale=False, residency='unknown')


def _population(q):
    row = DESIGN[q['pair'] - 1]
    assert row[:-1] == tuple(q[f] for f in ('block', 'width', 'pad', 'k',
        'stride', 'dedup', 'fillfactor', 'n', 'layout', 'empty'))
    left, right, bulk, narrow, x, y, ma, mi, joint = row[-1]
    n = q['n']
    tail = n - left - right - bulk - x - y - ma - mi + joint
    assert 0 < narrow < tail and (x > 0) == (y > 0) == (q['empty'] == 'disjoint')
    assert 3*n <= 100*min(ma,mi) and 100*max(ma,mi) <= 10*n
    assert 0 < joint < min(ma,mi)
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
        'interleave': f'(z::bigint*1913+457)%{n},z',
        'tiles': 'hashint8((z/29+3607)::bigint),z%29,z',
        'zigzag': 'tenant%5,z%97,hashint8((z+71039)::bigint),z',
        'shards': 'hashint8((z/13+37181)::bigint),tenant DESC,z'
    }[q['layout']]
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
    SELECT first_z+j AS z, CASE WHEN ag=0 THEN 20000+j%{da} ELSE ag END AS g,
           CASE WHEN ig=0 THEN 20000+j%{di} ELSE ig END AS h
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
