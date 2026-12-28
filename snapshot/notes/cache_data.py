"""Independent fixtures for partially resident heaps. Pure SQL generation.

jobs yields (tag, q). Each pair shares all logical rows, schema, fill
factors, dedup and query arguments. Only the permutation at INSERT changes.
keys(q) maps a query name to (arguments for EXECUTE probe(...), row count).
positions(q, name) returns two sorted lists of 1-based insertion positions,
one for each predicate before intersection. This is heap order, not the
traversal order of I=(tenant_id,id) when there are several tenants.

Use (position-1)//q['per_page'] for a zero-based heap block number.
The SQL checks this mapping for EVERY row before returning. q['pages']
is the heap length in blocks, q['block'] the block size in KiB. No fixture
issues any warmup, cache inspection or eviction. Set residency separately
after setup, since building indexes and VACUUM ANALYZE also access pages.

Pairs 1 and 2 compare contiguous ranges to strides across the full heap.
Pairs 3 and 4 hold individual block counts fixed. With 'together', needle
and empty use the same set of pages for A and I. With 'apart', their
page intersections are exactly the joint TID count (small or zero).
All pairs include a broad scan. Real timing and residency are unknown.
"""

# block KiB, width, pad, tenant count, tenant stride, dedup, heap/index
# fill factors, heap pages, descending, A rows, I rows, joint, background.
# The two I keys have equal cardinality. One intersects A and one does not.
DESIGN = (
    (8,  168, 252,  1, 1, True,  100, 91, 2971, False, 5271, 4657, 17, 1741),
    (32, 336, 284,179, 1, True,   68, 79,  829, True,  3447, 2951, 71, 2017),
    (8,  384, 508, 71, 5, False,  74, 83, 3507, False, 1169, 1169, 11,  503),
    (32, 584, 468,  1, 1, False,  88, 94,  930, True,   310,  310,  3,  719),
)
PROBES = {'needle': (41, 53), 'empty': (41, 71), 'bulk': (43, 73)}


def jobs():
    for pair, row in enumerate(DESIGN, 1):
        block, w, pad, k, stride, dedup, ff, iff, pages, reverse, a, i, j, u = row
        # x86-64 heap header 24, bigint 8, integer 4, two 4-byte varlena
        # headers. Both text fields are inline. Add the page line pointer.
        assert w > 126 and pad > 126 and w % 8 == 0 and pad % 8 == 4
        size = block*1024
        pp = (size-24-size*(100-ff)//100)//(44+w+pad+4)
        n = pages*pp
        assert pages*size <= 31*2**20 and 0 < j < min(a, i) and n > a+2*i+u
        if pair <= 2:
            layouts = (('packed', 1), ('striped', pages))
        else:
            assert 3*a == pages and a == i
            layouts = (('together', a), ('apart', pages))
        for layout, span in layouts:
            tag = f'h{pair:02d}-b{block}-w{w}-k{k}-n{n}-{layout}'
            yield tag, dict(tag=tag, pair=pair, block=block, width=w, pad=pad,
                            k=k, stride=stride, dedup=dedup, fillfactor=ff,
                            index_fillfactor=iff, pages=pages, per_page=pp,
                            n=n, rows=n, layout=layout, span=span,
                            reverse=reverse, stale=False, residency='unknown')


def _cells(q):
    a, i, joint, unique = DESIGN[q['pair']-1][-4:]
    bulk = q['n'] - a - 2*i + joint - unique
    # Logical serial intervals, assigned in this order starting at 0.
    # The final interval expands to unique, non-probed text and id codes.
    # Split off 'joint' bulk rows ahead of the I-only run so it starts
    # at slot 'joint' in the second stripe. Thus the I prefix at 0..joint-1
    # and its continuation cover distinct pages even in 'together'.
    return ((41,53,joint), (41,73,a-joint), (43,73,joint),
            (43,53,i-joint), (43,71,i), (43,73,bulk-joint), (0,0,unique))


def _text(q, g):
    return f"rpad('{g:08d}',{q['width']},'c')"


def _id(h):
    return 741013 + 19*h


def keys(q):
    cells = _cells(q)
    return {name: (f"{_text(q,a)},{_id(i)}",
                   sum(count for g,h,count in cells if g == a and h == i))
            for name,(a,i) in PROBES.items()}


def positions(q, k):
    """Analytic permutation of the two serial sets. No SQL or RNG.

    Transpose each rectangle of span pages x per_page slots. For a
    zero-based logical serial z, divmod by tile size identifies the tile
    and local serial. Dividing the latter by span gives (slot, page).
    Reversing all physical positions preserves the page intersections.
    """
    a, i = PROBES[k]
    span, pp, n = q['span'], q['per_page'], q['n']
    tile = span*pp
    assert n % tile == 0
    reverse = q['reverse']
    def pos(z):
        base, local = divmod(z, tile)
        slot, page = divmod(local, span)
        offset = base*tile + page*pp + slot
        return n-offset if reverse else offset+1
    A, I, start = [], [], 0
    for g, h, count in _cells(q):
        if g == a or h == i:
            part = [pos(z) for z in range(start, start+count)]
            if g == a:
                A.extend(part)
            if h == i:
                I.extend(part)
        start += count
    assert start == n
    A.sort()
    I.sort()
    return A, I


def fixture(q):
    n, w, pad, k, step = (q[f] for f in ('n', 'width', 'pad', 'k', 'stride'))
    span, pp = q['span'], q['per_page']
    tile = span*pp
    assert q['pages']*pp == n == q['rows'] and n % tile == 0
    serial, values = 0, []
    for a, i, count in _cells(q):
        values.append(f'({serial},{count},{a},{i})')
        serial += count
    assert serial == n
    values = ',\n       '.join(values)
    # Zero-based offset. The stored pad encodes the logical serial plus
    # one so check SQL can recover it independently of the insertion order.
    offset = f'(z/{tile})*{tile}+(z%{span})*{pp}+(z%{tile})/{span}'
    if q['reverse']:
        offset = f'{n-1}-({offset})'
    dedup = 'on' if q['dedup'] else 'off'
    options = f"fillfactor={q['index_fillfactor']},deduplicate_items={dedup}"
    checks = [f"count(*)={n}", f"count(DISTINCT tenant_id)={k}",
              f"count(DISTINCT z)={n}", f"min(z)=0 AND max(z)={n-1}",
              f"bool_and(tid=format('(%s,%s)',pos/{pp},1+pos%{pp})::tid)",
              f"bool_and(octet_length(a)={w} AND octet_length(pad)={pad})"]
    for name, (_, expected) in keys(q).items():
        a, i = PROBES[name]
        aa, ii = f"a={_text(q,a)}", f"id={_id(i)}"
        A, I = positions(q, name)
        assert len(set(A).intersection(I)) == expected
        for cond, stream in ((aa,A), (ii,I)):
            blocks = len({(pos-1)//pp for pos in stream})
            checks += [f"count(*) FILTER (WHERE {cond})={len(stream)}",
                       f"count(DISTINCT pos/{pp}) FILTER (WHERE {cond})={blocks}"]
        checks.append(f"count(*) FILTER (WHERE {aa} AND {ii})={expected}")
    check = '\n    AND '.join(dict.fromkeys(checks))
    return rf"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
CREATE TABLE public.t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text)
    WITH (autovacuum_enabled=false,parallel_workers=0,fillfactor={q['fillfactor']});
ALTER TABLE public.t ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH cells(first_z,amount,acode,icode) AS (
    VALUES {values}
), expanded AS (
    SELECT first_z+j AS z, CASE WHEN acode=0 THEN 500000+j ELSE acode END AS g,
           CASE WHEN icode=0 THEN 500000+j ELSE icode END AS h
    FROM cells CROSS JOIN LATERAL generate_series(0,amount-1) AS series(j)
)
INSERT INTO public.t SELECT 741013+19*h,
       CASE WHEN z%{step}=0 THEN 1+(z/{step})%{k} ELSE 1 END,
       rpad(lpad(g::text,8,'0'),{w},'c'), rpad(lpad((z+1)::text,8,'0'),{pad},'w')
    FROM expanded ORDER BY {offset};
CREATE INDEX t_a ON public.t(a) WITH ({options});
CREATE INDEX t_by_id ON public.t(tenant_id,id) WITH ({options});
ALTER TABLE public.t ALTER COLUMN a SET STATISTICS 200,
                     ALTER COLUMN id SET STATISTICS 200,
                     ALTER COLUMN tenant_id SET STATISTICS 200;
VACUUM (ANALYZE, PARALLEL 0) public.t;
WITH stored AS (
    SELECT ctid AS tid, id, tenant_id, a, pad, left(pad,8)::int-1 AS z FROM public.t
), placed AS (
    SELECT *, {offset} AS pos FROM stored
)
SELECT 1 / (({check})::int) AS data_ok FROM placed \gset
SELECT 1 / ((pg_relation_size('public.t'::regclass)={q['pages']*q['block']*1024}
    AND pg_relation_size('public.t'::regclass)<=32505856
    AND pg_relation_size('public.t_a'::regclass)<=26214400
    AND pg_relation_size('public.t_by_id'::regclass)<=26214400)::int) AS size_ok \gset
"""
