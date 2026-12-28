"""Blind fixtures for the cost of planning versus reusing a prepared plan.

Each pair fixes the physical order, widths, tenants and every queried
predicate's matching row positions. Only the *unqueried* background
changes. In a_rich its text values are all distinct, and its bigint values
repeat over a small domain. In i_rich we transpose those domain sizes.
This changes the information available for unbound parameters, including
global distinct counts. It can also change the size of the two indexes.
It does not prescribe which plan should win.

left:   rare text, very common bigint
right:  very common text, rare bigint
bulk:   both common, many returned rows
empty:  no rows, for four different reasons across the four pairs

The fixture does not PREPARE, execute a probe, set plan_cache_mode or
choose a warm-up schedule. Each measured history needs its own PREPARE.
The key labels are population descriptions, not suggested execution order.
"""

# block KiB, text bytes, pad bytes, tenants, tenant stride, dedup,
# fillfactor, n, placement, empty case, then
# (left, right, background, smaller domain, disjoint text, disjoint id).
DESIGN = (
    (8,   48, 180,   1, 1, True,  100, 10921, 'scatter', 'cross',
     (1, 1,  113,  3,    0,    0)),
    (32, 144,  84,   4, 3, False,  97, 83711, 'tenant',  'miss_a',
     (2, 1, 5641, 11,    0,    0)),
    (8,  384, 436,  17, 1, False,  85, 31441, 'ranges',  'miss_i',
     (1, 3, 5551, 23,    0,    0)),
    (32, 648, 244, 103, 7, True,   87, 34987, 'bands',   'disjoint',
     (7, 5, 7237,  5, 2101, 3029)),
)


def jobs():
    """Eight JSON-safe jobs. 'n' is total rows, 'pair' is 1-based."""
    for pair, row in enumerate(DESIGN, 1):
        block, w, pad, k, stride, dedup, ff, n, layout, empty, _ = row
        for variant in ('a_rich', 'i_rich'):
            tag = f'reuse{pair:02d}-b{block}-w{w}-k{k}-n{n}-{variant}'
            yield tag, dict(tag=tag, pair=pair, block=block, width=w, pad=pad,
                            k=k, stride=stride, dedup=dedup, fillfactor=ff,
                            n=n, rows=n, layout=layout, empty=empty,
                            variant=variant, stale=False, residency='unknown')


def _population(q):
    row = DESIGN[q['pair'] - 1]
    assert row[:-1] == tuple(q[f] for f in ('block', 'width', 'pad', 'k',
        'stride', 'dedup', 'fillfactor', 'n', 'layout', 'empty'))
    left, right, tail, narrow, x, y = row[-1]
    bulk = q['n'] - left - right - tail - x - y
    assert 0 < narrow < tail < bulk and (x > 0) == (y > 0) == (q['empty'] == 'disjoint')
    domains = {'a_rich': (tail, narrow), 'i_rich': (narrow, tail)}
    da, di = domains[q['variant']]
    # Each entry gives the text code, id code and number of rows. The
    # background (0,0) expands into codes >= 20000, never bound by keys().
    cells = ((101,17,left), (17,101,right), (203,17,x), (17,203,y),
             (0,0,tail), (17,17,bulk))
    return cells, da, di


def _probes(q):
    # cross combines two present rare values; disjoint combines two
    # populated intermediate groups. 907 is absent on both columns.
    empty = {'cross': (101,101), 'miss_a': (907,17),
             'miss_i': (17,907), 'disjoint': (203,203)}[q['empty']]
    return {'left': (101,17), 'right': (17,101), 'bulk': (17,17), 'empty': empty}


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
        'scatter': 'hashint8((z+176183)::bigint),z',
        'tenant': 'tenant,hashint8((z+98197)::bigint),z',
        'ranges': 'z DESC',
        'bands': 'z%79,(z/79)%13,z'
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
SELECT 1 / ((pg_table_size('public.t'::regclass)<=41943040
    AND pg_total_relation_size('public.t_a'::regclass)<=31457280
    AND pg_total_relation_size('public.t_by_id'::regclass)<=31457280)::int) AS size_ok \gset
"""
