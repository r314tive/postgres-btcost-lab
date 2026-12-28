"""Same exact pg_stats.correlation, different heap coverage by key.

The even and odd physical slots carry two ordered alphabets with identical
frequency spectra. We exchange a compact and a periodic permutation between
them. The total rank cross product is unchanged, including ties. See
heap-twins.md. No updates, deletions, old versions or sample extrapolation.
"""
import random
import struct

if __package__:
    from . import stride_test as test
else:
    import stride_test as test

p = test.s.p
d = test.d
NAMES = test.NAMES.copy()
DESIGN = ((12, 144, 19), (16, 232, 127), (20, 312, 1280))


def _pattern(unit):
    half = 1024*unit
    sizes = [unit << j for j in range(8)]
    gaps = (half-sum(sizes))//9
    compact, spread = [9]*half, [9]*half
    starts, steps, anchors = [], [], []
    for j, size in enumerate(sizes):
        rank = sum(sizes[:j])
        start = {12: rank, 16: half-rank-size, 20: rank+(j+1)*gaps}[unit]
        step = half//size
        mid = start+(size-8)//2
        anchor = mid + (j-mid) % 8
        assert step*size == half and step % 8 == 0
        assert start <= anchor < start+size and anchor % 8 == j
        assert all(compact[i] == 9 for i in range(start, start+size))
        assert all(spread[i] == 9 for i in range(anchor % step, half, step))
        compact[start:start+size] = [j+1]*size
        spread[anchor % step::step] = [j+1]*size
        starts.append(start)
        steps.append(step)
        anchors.append(anchor)
    return sizes, starts, steps, anchors, compact, spread


def _dot(left, right):
    # Equal keys are ordered by input position, as in compare_scalars().
    values = [x for a, b in zip(left, right, strict=True) for x in (a, 100+b)]
    rows = sorted(range(len(values)), key=values.__getitem__)
    return sum(i*pos for i, pos in enumerate(rows))


def jobs():
    for unit, width, K in DESIGN:
        sizes, starts, steps, anchors, compact, spread = _pattern(unit)
        n = 2048*unit
        dot = _dot(compact, spread)
        assert dot == _dot(spread, compact)
        sx = n*(n-1)//2
        sxx = sx*(2*n-1)//3
        rho = (n*dot-sx*sx)/(n*sxx-sx*sx)
        bits = struct.pack('>f', rho).hex()
        # All probe ids lie at the intersection of the two assignments.
        offsets = [2*x+1-key for key, x in enumerate(anchors, 1)]
        assert all(j+off > 8 for j, off in enumerate(offsets, 1))
        for b, L, h in ((8, 261, 16), (32, 1051, 64)):
            pair = f'twin-b{b}-n{n}'
            order = NAMES.copy()
            random.Random(pair+'audit').shuffle(order)
            for layout, codes in (('cluster', compact), ('spread', spread)):
                tag = pair+'-'+layout
                pages = [len({2*i//h for i, v in enumerate(codes) if v == j})
                         for j in range(1, 9)]
                q = dict(tag=tag, pair=pair, layout=layout, block=b, L=L,
                         k=K, actual=K, initial=n, n=n, width=width, pad=460-width,
                         sizes=sizes, starts=starts, steps=steps, anchors=anchors,
                         offsets=offsets, arms=p.p.ARM.copy(), hook=d.c.LIB,
                         hook_build=d.c.BUILD, h=h, heap_pages=pages,
                         rank_dot=dot, corr_hex=bits)
                yield tag, dict(p.v.params(q, 'heap_twins'), reps=3,
                                order=order.copy(), meter=d.PLUGIN[str(b)])


def fixture(q):
    """Fresh, fixed-width heap plus the same two lab hooks as stride_test."""
    assert q['layout'] in ('cluster', 'spread')
    n, h, width, pad, K = (q[k] for k in ('n', 'h', 'width', 'pad', 'actual'))
    assert width+pad == 460 and h == (q['block']*1024-24)//508
    assert n <= 105000 and n % h == 0
    specs = list(zip(q['starts'], q['steps'], q['anchors'], q['sizes'], strict=True))
    compact = ' '.join(f'WHEN r>={lo} AND r<{lo+size} THEN {j}'
                       for j, (lo, step, x, size) in enumerate(specs, 1))
    periodic = ' '.join(f'WHEN r%{step}={x%step} THEN {j}'
                        for j, (lo, step, x, size) in enumerate(specs, 1))
    lane = 0 if q['layout']=='cluster' else 1
    # This template is used solely to copy the library checks and function
    # registration. The executed SQL creates each table once from scratch.
    template = p.v.fixture(dict(q, layout='fan'))
    suffix = template.split('AS prior_ok FROM pg_stats', 1)[1].split(r'\gset', 1)[1]
    assert suffix.count('CREATE FUNCTION lab_root_runs') == 1
    checks = []
    for j, (_, _, anchor, size) in enumerate(specs, 1):
        key = f"a=rpad('s{j:07d}',{width},'x')"
        checks += [f'count(*) FILTER (WHERE {key})={size}',
                   f'count(DISTINCT blk) FILTER (WHERE {key})={q["heap_pages"][j-1]}',
                   f'count(*) FILTER (WHERE {key} AND id={p.ID+43*(2*anchor+1)})=1']
    tests = '\n    AND '.join(checks)
    return rf"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text COLLATE "C" NOT NULL,
    pad text NOT NULL) WITH (autovacuum_enabled=false,parallel_workers=0,fillfactor=100);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH positions AS (
    SELECT i, i/2 AS r, i%2 AS lane FROM generate_series(0,{n-1}) g(i)
), codes AS (
    SELECT i, 100*lane + CASE WHEN lane={lane} THEN
        CASE {compact} ELSE 9 END
        ELSE CASE {periodic} ELSE 9 END END AS akey
    FROM positions
)
INSERT INTO t SELECT {p.ID}::bigint+43*(i+1),1+i%{K},
    rpad('s'||lpad(akey::text,7,'0'),{width},'x'),repeat('z',{pad})
    FROM codes ORDER BY i;
CREATE INDEX t_a ON t(a) WITH (deduplicate_items=off);
CREATE INDEX t_by_id ON t(tenant_id,id);
ALTER TABLE t ALTER COLUMN a SET STATISTICS 350, ALTER COLUMN id SET STATISTICS 350,
    ALTER COLUMN tenant_id SET STATISTICS 350;
VACUUM (FREEZE, ANALYZE, PARALLEL 0) t;
WITH ranked AS (
    SELECT id,tenant_id,a,pad,ctid,
      row_number() OVER (ORDER BY ctid)-1 AS i,
      row_number() OVER (ORDER BY a,ctid)-1 AS y,
      split_part(trim(both '()' from ctid::text),',',1)::int AS blk
    FROM t
)
SELECT 1 / ((count(*)={n} AND count(DISTINCT a)=18
    AND bool_and(id={p.ID}::bigint+43*(i+1) AND tenant_id=1+i%{K}
        AND octet_length(a)={width} AND octet_length(pad)={pad}
        AND ctid=format('(%s,%s)',i/{h},1+i%{h})::tid)
    AND sum(i*y)={q['rank_dot']} AND count(DISTINCT blk)={n//h}
    AND {tests})::int) AS physical_ok FROM ranked \gset
SELECT 1 / ((count(*)=1 AND bool_and(correlation IS NOT NULL AND
    encode(float4send(correlation),'hex')='{q['corr_hex']}'))::int) AS corr_ok
    FROM pg_stats WHERE schemaname='public' AND tablename='t'
    AND attname='a' AND NOT inherited \gset
""" + suffix
