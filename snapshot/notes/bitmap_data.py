"""Equal marginals, unequal intersections. SQL generation only.

n is the frequency of each of the five hot values on either side. Each
layout contains the same 12*n logical rows. Only the order of the heap
changes. Run both work_mem settings against that same database, in the
probe session. No work_mem setting is baked into the data.

The zero probe has disjoint TIDs for its two index conditions. Interleaving
puts the two sets on the same heap pages, so page-level bitmap matches can
still require rechecks. Full, partial, one and zero all have n candidates
per index before the AND. The actual BitmapAnd plan is up to the caller.
"""

LAYOUTS = ('packed', 'striped', 'shuffled')


def jobs():
    # Keep tuple width, all argument values and cardinalities fixed when
    # changing the number of unbound tenant_id prefixes or the block size.
    n, width = 3600, 320
    for block in (8, 32):
        for k in (1, 45, 450):
            for layout in LAYOUTS:
                tag = f'b{block}-w{width}-k{k}-n{n}-{layout}'
                yield tag, dict(tag=tag, block=block, width=width, n=n, k=k,
                                rows=12*n, layout=layout)


def _arguments(n):
    # name, text group code, bigint argument, joint cardinality
    return (('full', 1, 1, n),
            ('partial', 2, 2, n // 8),
            ('one', 4, 4, 1),
            ('zero', 1, 2, 0),
            ('rare', 6, 6, 1),
            ('absent', 900000, 1, 0))


def _value(group, width):
    return f"rpad('{group:06d}',{width},'q')"


def keys(p):
    """Return arguments for EXECUTE probe(<args>) and exact output rows."""
    return {name: (f"{_value(group, p['width'])},{ident}", count)
            for name, group, ident, count in _arguments(p['n'])}


def fixture(p):
    n, w, k, layout = p['n'], p['width'], p['k'], p['layout']
    if n % 8 or n % k or not 128 <= w <= 1000 or not 8 <= n <= 3600:
        raise ValueError('invalid marginal size, width or tenant count')
    # In each stripe the hot ids are a permutation of 1..5. The remaining
    # seven rows have globally unique codes starting at 6. Changing k leaves
    # all (a,id) pairs untouched. Both sides see all k prefixes equally.
    ordering = dict(packed='g, ident, s, lane',
                    striped='s, lane',
                    shuffled='hashint8((12*s+lane)::bigint), s, lane')[layout]
    tests = [f'count(*) = {12*n}', f'count(DISTINCT tenant_id) = {k}',
             f'count(DISTINCT a) = {7*n+5}', f'count(DISTINCT id) = {7*n+5}',
             f'min(octet_length(a)) = {w}', f'max(octet_length(a)) = {w}']
    for i in range(1, 6):
        tests += [f"count(*) FILTER (WHERE a={_value(i,w)}) = {n}",
                  f"count(*) FILTER (WHERE id={i}) = {n}"]
    tests += [f"count(*) FILTER (WHERE a={_value(g,w)} AND id={ident}) = {count}"
              for _, g, ident, count in _arguments(n)]
    tests += [f"count(*) FILTER (WHERE a={_value(900000,w)}) = 0"]
    checks = '\n    AND '.join(tests)
    # ~1324 bytes per item including the line pointer: six items on 8 KiB,
    # 24 on 32 KiB. Check the actual geometry independently via ctid.
    # At 64 KiB the x86-64 bitmap budget is about 1024 / 372 exact pages.
    pages = n if p['block'] == 8 else n // 2
    condition = {
        'packed': 'both_pages <= 1 AND greatest(a_pages,id_pages) <= ' + str(pages//5+2),
        'striped': f'both_pages >= {pages*9//10}',
        'shuffled': f'both_pages >= {n//8} AND least(a_pages,id_pages) >= {pages//2}'
    }[layout]
    return rf"""SET max_parallel_workers_per_gather = 0;
SET max_parallel_maintenance_workers = 0;
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text)
    WITH (autovacuum_enabled=false,parallel_workers=0);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH stripes AS (
    SELECT s, lane, CASE WHEN lane<=5 THEN lane ELSE 7*s+lane END AS g
    FROM generate_series(0,{n-1}) AS stripes(s)
    CROSS JOIN generate_series(1,12) AS lanes(lane)
)
INSERT INTO t
SELECT CASE WHEN lane IN (2,3) AND s%8<>0 THEN 5-lane
            WHEN lane IN (4,5) AND s<>0 THEN 9-lane
            ELSE g END AS ident,
       1+s%{k}, rpad(lpad(g::text,6,'0'),{w},'q'), repeat('x',{1272-w})
FROM stripes ORDER BY {ordering};
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
ALTER TABLE t ALTER COLUMN a SET STATISTICS 200,
              ALTER COLUMN id SET STATISTICS 200,
              ALTER COLUMN tenant_id SET STATISTICS 200;
VACUUM (PARALLEL 0) t;
ANALYZE t;
SELECT 1 / (({checks})::int) AS data_ok FROM t \gset
WITH per_page AS (
    SELECT split_part(substr(ctid::text,2),',',1)::int AS blockno,
           bool_or(a={_value(1,w)}) AS by_a, bool_or(id=2) AS by_id
    FROM t GROUP BY 1
), footprint AS (
    SELECT count(*) FILTER (WHERE by_a) AS a_pages,
           count(*) FILTER (WHERE by_id) AS id_pages,
           count(*) FILTER (WHERE by_a AND by_id) AS both_pages
    FROM per_page
)
SELECT 1 / (({condition})::int) AS layout_ok FROM footprint \gset
SELECT 1 / ((pg_total_relation_size('t'::regclass) < 100000000)::int) AS size_ok \gset
"""
