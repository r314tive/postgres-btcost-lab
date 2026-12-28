"""Direct control of TIDs m, occupied heap blocks D and contiguous runs R.

Each key owns a different band of tuple offsets on a heap page. That
band is enabled on exactly D pages in R equally spaced windows. Varying
R keeps every result id, tuple position, tenant, key count and D fixed.
See tid-stress.md for the two panels and the guest/client adapters.
"""
from itertools import accumulate
import random

if __package__:
    from . import heap_plan as hp
else:
    import heap_plan as hp

NAMES = hp.NAMES.copy()


def stream():
    n = 36864
    for b, L, h in ((8, 261, 24), (32, 1051, 96)):
        P = n//h
        for panel, width, K, density, pages in (
            ('grid', 132, 12288, [1,2,4,8,1,2,4,1], [24,24,24,24,192,96,48,384]),
            ('tail', 160, 384, [1,1,1,1,1,1,6,h-12], [16,32,64,128,192,384,192,32]),
        ):
            left = list(accumulate(density, initial=0))
            assert left[-1] <= h and all(P % D == 0 for D in pages)
            sizes = [c*D for c, D in zip(density, pages)]
            # Starting at a multiple of D keeps the selected runs from
            # crossing the physical end of the file, even after rotation.
            start = [D*((7*j+5) % (P//D)) for j, D in enumerate(pages)]
            anchors = [blk*h+lo+c//2 for blk, lo, c in zip(start, left, density)]
            # 1753 is coprime to n. These ids never equal a placeholder.
            offsets = [20000 + (1753*i+371) % n - j for j, i in enumerate(anchors, 1)]
            assert len(set(anchors)) == len({off+j for j, off in enumerate(offsets,1)}) == 8
            series = f'tid-{panel}-b{b}'
            order = NAMES.copy()
            random.Random(series+'order').shuffle(order)
            for locality, R in (('one', 1), ('four', 4), ('eight', 8), ('single', None)):
                tag = series+'-'+locality
                runs = [1 if D == P else R or D for D in pages]
                assert all(P % r == D % r == 0 for D, r in zip(pages, runs))
                q = dict(tag=tag, series=series, locality=locality, layout='fan',
                         n=n, initial=n, k=K, actual=K, per=n//K, block=b, L=L,
                         width=width, pad=292-width, h=h, anchors=anchors, offsets=offsets,
                         sizes=sizes, heap_pages=pages, heap_runs=runs, tid_per_page=density,
                         page_starts=start, arms=hp.p.p.ARM.copy(),
                         hook=hp.d.c.LIB, hook_build=hp.d.c.BUILD)
                yield tag, dict(hp.p.v.params(q, 'tid_'+panel), order=order.copy(),
                                reps=5, runs=9, meter=hp.d.PLUGIN[str(b)])


def fixture(q):
    """No client commands or meter registration here. Insert into a fresh heap."""
    n, h, width, pad, K = (q[k] for k in ('n','h','width','pad','actual'))
    P = n//h
    assert width+pad == 292 and h == (q['block']*1024-24)//340 and n % h == 0
    rules, wanted, lo = [], [], 0
    specs = zip(q['sizes'], q['heap_pages'], q['heap_runs'], q['tid_per_page'],
                q['page_starts'], q['offsets'], strict=True)
    for j, (m, D, R, c, base, off) in enumerate(specs, 1):
        assert D*c == m and D % R == P % R == 0 and base % D == 0
        rules.append(f'WHEN slot>={lo} AND slot<{lo+c} AND '
                     f'(blk+{P-base})%{P//R}<{D//R} THEN {j}')
        lo += c
        wanted.append(f'({j},{m},{D},{R},{c},{hp.p.ID+43*(off+j)})')
    assert lo <= h and len(wanted) == 8
    # Retain exactly the two ordinary lab registrations. The SQL sent
    # to the guest contains no stale load, deletion or tuple update.
    tail = hp.p.v.fixture(q).split('AS prior_ok FROM pg_stats',1)[1].split(r'\gset',1)[1]
    assert tail.count('CREATE FUNCTION lab_root_runs') == 1
    return rf"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text COLLATE "C" NOT NULL,
    pad text NOT NULL) WITH (autovacuum_enabled=false,parallel_workers=0,fillfactor=100);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH slots AS (
    SELECT i, i/{h} AS blk, i%{h} AS slot FROM generate_series(0,{n-1}) g(i)
), classified AS (
    SELECT i, CASE {' '.join(rules)} ELSE 900 END AS akey FROM slots
)
INSERT INTO t SELECT {hp.p.ID}::bigint+43*(20000+(1753*i+371)%{n}),1+i%{K},
    rpad('s'||lpad(akey::text,7,'0'),{width},'x'),repeat('z',{pad})
    FROM classified ORDER BY i;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
ALTER TABLE t ALTER COLUMN a SET STATISTICS 350, ALTER COLUMN id SET STATISTICS 350,
    ALTER COLUMN tenant_id SET STATISTICS 350;
VACUUM (FREEZE, ANALYZE, PARALLEL 0) t;
WITH ordered AS (
    SELECT ctid,id,tenant_id,row_number() OVER (ORDER BY ctid)-1 AS i FROM t
)
SELECT 1 / ((count(*)={n} AND count(DISTINCT id)={n}
    AND count(DISTINCT tenant_id)={K}
    AND bool_and(ctid=format('(%s,%s)',i/{h},1+i%{h})::tid
        AND id={hp.p.ID}::bigint+43*(20000+(1753*i+371)%{n})
        AND tenant_id=1+i%{K}))::int) AS shape_ok FROM ordered \gset
WITH wanted(j,m,d,r,c,hit) AS (VALUES {','.join(wanted)}),
blocks AS (
    SELECT a,split_part(trim(both '()' from ctid::text),',',1)::int AS blk,
           count(*) AS amount FROM t GROUP BY 1,2
), adjacent AS (
    SELECT *,lag(blk) OVER (PARTITION BY a ORDER BY blk) AS prev FROM blocks
), observed AS (
    SELECT a, sum(amount) AS tids, count(*) AS pages, min(amount) AS lo, max(amount) AS hi,
           count(*) FILTER (WHERE prev IS NULL OR blk<>prev+1) AS runs
    FROM adjacent GROUP BY a
)
SELECT 1 / ((count(*)=8 AND bool_and(o.tids=w.m AND o.pages=w.d AND o.runs=w.r
    AND o.lo=w.c AND o.hi=w.c AND t.a=o.a))::int) AS occupancy_ok
    FROM wanted w JOIN observed o ON o.a=rpad('s'||lpad(w.j::text,7,'0'),{width},'x')
    JOIN t ON t.id=w.hit \gset
""" + tail
