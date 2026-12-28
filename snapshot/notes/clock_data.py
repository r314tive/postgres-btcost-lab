"""Fixed holdout for timing seven PostgreSQL access paths. Data only.

The population is a sparse contingency table, with a different set of
cell counts and a different physical permutation in each design. No
measured costs, planner outputs or training archives enter the design.

* needle and empty have two populated index inputs, with a small or
  empty intersection. In scattered layouts an exact BitmapAnd can avoid
  most heap accesses. Varying fanout, key width and dedup varies its cost.
* bulk reaches most rows in some compact designs, favoring a sequential
  pass. blend ranges from weak to strong positive association.
* only_a and only_i have one selective input each, in opposite directions.

These are intended contrasts, not assertions about which path wins.
No query primes, flushes or inspects shared buffers. Residency is unknown
at handoff. The runner must record the observed hit/read split separately.
Construction, verification and VACUUM ANALYZE are not timing samples.
True cell counts stay in the fixture generator, out of the job parameters.
Use expected row counts only for validation, never as timing covariates.
"""

# block KiB, text width, pad width, tenant count, tenant stride, dedup,
# rows, heap order, then (needle A, I, joint, blend A, I, joint,
# selective A, selective I, unique background rows). Counts are absolute.
DESIGN = (
    (8,   53,   98,   1, 1, True,  92531, 'hash',
     (7981, 5673,   3,  3196, 4751,  583,   1,   7, 5031)),
    (32, 121,   83,   1, 1, False, 76241, 'hash',
     (1447, 1953,   1,   681,  735,  448,  11,   1, 1027)),
    (8,  237,  359,  13, 1, True,  66521, 'hash',
     (9903,12833,  67,  3807, 9211, 3307,  47, 211, 4401)),
    (32, 343,  521,  83, 5, False, 55471, 'bands',
     (5761, 5871, 142, 12593, 3927, 1739, 349,  21, 1287)),
    (8,  541,  671,   1, 1, False, 37013, 'a',
     (3517, 2567,   0,  6313, 6241, 5931, 227, 283, 2407)),
    (32, 725,  305,  17, 1, True,  47999, 'i',
     (3451, 1691,   4,  7463, 8153,  107, 321, 173, 1570)),
    (8,  847,  214, 487, 3, False, 44459, 'hash',
     (2419, 4831,   1,  1049, 3801,  547,  47,  97, 3869)),
    (32, 939,  587,   1, 1, True,  31229, 'hash',
     (7307, 4607,   7,  4987, 3871, 1037,   1,  23, 1572)),
    (8,   72, 1457, 117, 9, True,  27109, 'chunks',
     (7631, 4131,  64,  3113, 2663, 1304, 184, 239, 2161)),
    (32, 410,  286, 251, 1, False, 71317, 'tenant',
     (2334,10519,  83,  4433, 9641, 2213,   3, 567, 5227)),
    (8,  164,   82,   1, 1, False, 23113, 'hash',
     ( 234,  297,   1,   112,  209,   71,   1,   3,  273)),
    (32, 660,  783,  29, 7, True,  28907, 'bands',
     (3761, 6893, 173,  5101, 3071, 2879,  61,  31, 1703)),
)

# The background has distinct codes >= 200001, disjoint from these cells.
PROBES = (('needle', 71, 71), ('empty', 71, 83), ('bulk', 59, 59),
          ('blend', 83, 83), ('only_a', 97, 59), ('only_i', 59, 97))


def _cells(n, sizes):
    a, i, joint, u, v, overlap, sa, si, unique = sizes
    assert 0 <= joint < min(a, i) and 0 < overlap < min(u, v)
    remaining = n - (a+i-joint) - (u+v-overlap) - sa - si - unique
    assert min(remaining, sa, si, unique) > 0
    # Each tuple is (text code, id code, row count). The last cell is
    # expanded to 'unique' distinct pairs by the SQL generator.
    return ((71, 71, joint), (71, 59, a-joint), (59, 71, i-joint),
            (83, 83, overlap), (83, 59, u-overlap), (59, 83, v-overlap),
            (97, 59, sa), (59, 97, si), (59, 59, remaining),
            (0, 0, unique))


def _frequencies(n, sizes):
    cells = _cells(n, sizes)
    return {name: [sum(z for x,y,z in cells if x == a),
                   sum(z for x,y,z in cells if y == i),
                   sum(z for x,y,z in cells if (x,y) == (a,i))]
            for name, a, i in PROBES}


def jobs():
    for j, (block, width, pad, k, stride, dedup, n, layout, sizes) in enumerate(DESIGN, 1):
        tag = f'c{j:02d}-b{block}-w{width}-k{k}-n{n}-{layout}'
        assert 20000 <= n <= 100000 and n//stride >= k
        yield tag, dict(tag=tag, case=j, block=block, width=width, pad=pad, k=k,
                        stride=stride, dedup=dedup, layout=layout, n=n, rows=n,
                        seed=81371+131*j, stale=False, residency='unknown')


def _sizes(p):
    profile = DESIGN[p['case']-1]
    assert profile[:-1] == tuple(p[k] for k in (
        'block', 'width', 'pad', 'k', 'stride', 'dedup', 'n', 'layout'))
    return profile[-1]


def _text(code, width):
    return f"rpad('{code:08d}',{width},'t')"


def _id(code):
    return 170009 + 113*code


def keys(p):
    """Values are (arguments for EXECUTE probe(...), exact result rows)."""
    freq = _frequencies(p['n'], _sizes(p))
    return {name: (f"{_text(a,p['width'])},{_id(i)}", freq[name][2])
            for name, a, i in PROBES}


def fixture(p):
    n, w, pad, k, stride = (p[f] for f in ('n', 'width', 'pad', 'k', 'stride'))
    sizes = _sizes(p)
    freq = _frequencies(n, sizes)
    cells = []
    start = 0
    for a, i, count in _cells(n, sizes):
        cells.append(f"({start},{count},{a},{i})")
        start += count
    assert start == n
    values = ',\n       '.join(cells)
    dedup = 'on' if p['dedup'] else 'off'
    mix = f"hashint8((r+{p['seed']})::bigint)"
    ordering = {'hash': f'{mix},r',
                'a': f'g,{mix},r',
                'i': f'tenant,h,{mix},r',
                'tenant': f'tenant,{mix},r',
                'bands': f'r%43,g,h,{mix},r',
                'chunks': f"hashint8((r/53+{p['seed']})::bigint),r"}[p['layout']]
    tests = [f"count(*)={n}", f"count(DISTINCT tenant_id)={k}",
             f"count(*) FILTER (WHERE tenant_id=1)={n-n//stride+(n//stride+k-1)//k}",
             f"min(octet_length(a))={w}", f"max(octet_length(a))={w}",
             f"min(octet_length(pad))={pad}", f"max(octet_length(pad))={pad}"]
    for name, a, i in PROBES:
        fa, fi, joint = freq[name]
        aa, ii = f"a={_text(a,w)}", f"id={_id(i)}"
        tests += [f"count(*) FILTER (WHERE {aa})={fa}",
                  f"count(*) FILTER (WHERE {ii})={fi}",
                  f"count(*) FILTER (WHERE {aa} AND {ii})={joint}"]
    checks = '\n    AND '.join(dict.fromkeys(tests))
    # The validation scan precedes ANALYZE. There are no measured probes
    # in the fixture. The physical limit applies to the heap alone.
    return rf"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text)
    WITH (autovacuum_enabled=false,parallel_workers=0);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH cells(first_row,amount,acode,icode) AS (
    VALUES {values}
), expanded AS (
    SELECT first_row+j AS r,
           CASE WHEN acode=0 THEN 200000+j ELSE acode END AS g,
           CASE WHEN icode=0 THEN 200000+j ELSE icode END AS h
    FROM cells CROSS JOIN LATERAL generate_series(1,amount) AS series(j)
), population AS (
    SELECT r,g,h,CASE WHEN r%{stride}=0 THEN 1+(r/{stride}-1)%{k} ELSE 1 END AS tenant
    FROM expanded
)
INSERT INTO t SELECT 170009+113*h,tenant,rpad(lpad(g::text,8,'0'),{w},'t'),
                     rpad(lpad(r::text,8,'0'),{pad},'w')
    FROM population ORDER BY {ordering};
CREATE INDEX t_a ON t(a) WITH (deduplicate_items={dedup});
CREATE INDEX t_by_id ON t(tenant_id,id) WITH (deduplicate_items={dedup});
SELECT 1 / (({checks})::int) AS data_ok FROM t \gset
ALTER TABLE t ALTER COLUMN a SET STATISTICS 400,
              ALTER COLUMN id SET STATISTICS 400,
              ALTER COLUMN tenant_id SET STATISTICS 400;
VACUUM (ANALYZE, PARALLEL 0) t;
SELECT 1 / ((pg_relation_size('t'::regclass)<=57671680)::int) AS heap_ok \gset
SELECT 1 / ((count(*)=3)::int) AS stats_ok FROM pg_stats
    WHERE schemaname='public' AND tablename='t' AND NOT inherited
      AND attname IN ('a','id','tenant_id') AND null_frac=0 \gset
"""
