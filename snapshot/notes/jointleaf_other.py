"""Negative control for btleafline on forward scans of a single B-tree key.

The AM guard is always false here. The question is whether adding it to
the tuple loop has a cost. All four tables have identical rows. Disable
deduplication so each matching row owns an ordinary leaf tuple. Order the
heap by key, vacuum it and disable competing paths for this control.

'rows' fetches every matching bigint over libpq. 'count' visits the same
matches with a scalar equality and sends one checked count, reducing the
contribution of result transmission. Compare each form across builds.
The existing reuse-pq client requires exactly two parameters, one bigint
output column and every returned value equal to parameter two. The timer
covers PQexecPrepared, including planning and receipt of the result.
Preparation, counters and validation of returned values are outside it.

The client uses paired ABBA or BAAB restarts. Each connection warms up on
one full round. Each measured round prepares a fresh statement per form
and cache mode. Optional explain(q) is a separate SQL-only check of the
first measured round, never part of the client clock.
"""
import inspect
import random
import sys
from collections import Counter, defaultdict
from statistics import median

if __package__:
    from . import reuse_live as live
else:
    import reuse_live as live

t = live.t
NAMES = ['base', 'btleafline']
MODES = ('auto', 'force_generic_plan', 'force_custom_plan')
SIZES = (1, 8, 35, 131, 557, 1741, 6353, 21997)
BANDS = {'all': (1, 8), 'short': (1, 3), 'medium': (4, 6), 'large': (7, 8)}


def jobs():
    for block in (8, 32):
        for scan in ('index', 'only'):
            tag = f'other-b{block}-{scan}'
            order = NAMES.copy()
            if (block == 32) != (scan == 'only'):
                order.reverse()
            yield tag, dict(tag=tag, stage='other', block=block, scan=scan,
                            sizes=list(SIZES), n=78107, runs=15,
                            order=order+order[::-1], client=live.CLIENT[str(block)])


def _groups(q):
    return [(4100000107+97*j, n) for j, n in enumerate(q['sizes'], 1)]


def fixture(q):
    groups = _groups(q)
    remainder = q['n'] - sum(q['sizes'])
    assert 0 < remainder < q['n'] <= 105000
    counts = ','.join(f'({a}::bigint,{n})' for a, n in groups)
    checks = ' AND '.join(f'count(*) FILTER (WHERE id={a})={n}' for a, n in groups)
    return rf"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
CREATE TABLE t(id bigint NOT NULL, payload text NOT NULL)
    WITH (autovacuum_enabled=false, parallel_workers=0);
WITH groupset(id,n) AS (VALUES {counts}), events AS (
    SELECT id, i FROM groupset CROSS JOIN LATERAL generate_series(1,n) AS g(i)
    UNION ALL SELECT 5200000000::bigint+i, i FROM generate_series(1,{remainder}) AS g(i)
)
INSERT INTO t SELECT id,rpad(i::text,96,'y') FROM events ORDER BY id,i;
CREATE INDEX t_id ON t USING btree(id) WITH (deduplicate_items=off);
ALTER TABLE t ALTER COLUMN id SET STATISTICS 350;
VACUUM (FREEZE, ANALYZE, PARALLEL 0) t;
VACUUM (DISABLE_PAGE_SKIPPING, PARALLEL 0) t;
SELECT 1 / ((count(*)={q['n']} AND {checks})::int) AS data_ok FROM t \gset
DO $$ DECLARE p record; BEGIN
    SELECT relpages,relallvisible INTO p FROM pg_class WHERE oid='t'::regclass;
    IF p.relpages<=0 OR p.relpages<>p.relallvisible THEN
        RAISE EXCEPTION 'expected all-visible table, pages %, visible %',p.relpages,p.relallvisible;
    END IF;
END $$;
SELECT 1 / ((indnatts=1 AND indnkeyatts=1 AND indisvalid)::int) AS ordinary_ok
    FROM pg_index WHERE indexrelid='t_id'::regclass \gset
"""


def queries(q):
    """form -> (prepared SQL, [(param1, param2, rows sent), ...]) in key order."""
    groups = _groups(q)
    return {
        'rows': ('SELECT id FROM t WHERE id>$1::bigint AND id<=$2::bigint',
                 [(a-1, a, n) for a, n in groups]),
        'count': ('SELECT count(*) FROM t WHERE id=$1::bigint HAVING count(*)=$2::bigint',
                  [(a, n, 1) for a, n in groups]),
    }


def settings(q):
    """One statement per line for the unmodified reuse-pq command parser."""
    return ['SET max_parallel_workers_per_gather=0;',
            'BEGIN ISOLATION LEVEL REPEATABLE READ;',
            'SET LOCAL jit=off;',
            'SET LOCAL enable_seqscan=off;',
            'SET LOCAL enable_bitmapscan=off;',
            'SET LOCAL enable_indexscan=on;',
            'SET LOCAL enable_indexonlyscan=' + ('on;' if q['scan']=='only' else 'off;')]


def _episodes(q):
    rng = random.Random('jointleaf-single-column-v1')
    for rep in range(-1, q['runs']):
        order = [(mode, form) for mode in MODES for form in queries(q)]
        keys = list(range(1, len(q['sizes'])+1))
        rng.shuffle(order)
        rng.shuffle(keys)
        for mode, form in order:
            yield rep, mode, form, keys


def _batch(q, plans, all_runs):
    lines, labels = settings(q), []
    forms = queries(q)
    for rep, mode, form, keys in _episodes(q):
        if plans and not all_runs and rep != 0:
            continue
        sql, args = forms[form]
        lines += [f'SET LOCAL plan_cache_mode={mode};',
                  'PREPARE probe(bigint,bigint) AS '+sql+';' if plans else '!'+sql]
        for key in keys:
            first, second, n = args[key-1]
            if plans:
                lines.append('EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) '
                             f'EXECUTE probe({first},{second});')
            else:
                lines.append(f'?{first}|{second}|{n}')
            labels.append([rep, mode, form, key, n])
        if not plans:
            lines.append('#')
            labels.append([rep, mode, form, 0, 0])
        lines.append('DEALLOCATE probe;')
    lines.append('ROLLBACK;')
    return fixture(q), '\n'.join(lines)+'\n', labels


def render(q):
    """Client workload. Labels are [round, mode, form, key, rows sent]."""
    return _batch(q, False, True)


def explain(q, all_runs=False):
    """Separate triallab workload. Set all_runs=True for the entire history."""
    return _batch(q, True, all_runs)


def check_plans(x):
    """Validate a triallab record made with explain(), including scan rows."""
    q = x['params']
    kind = 'Index Only Scan' if q['scan']=='only' else 'Index Scan'
    for part in x['parts']:
        for label, doc in zip(x['labels'], part['plans'], strict=True):
            _, _, form, key, n = label
            root = doc['Plan']
            assert root['Actual Rows'] == n
            assert root['Node Type'] == ('Aggregate' if form=='count' else kind)
            scan, = [u for u in t.nodes(root) if 'Index Name' in u]
            assert (scan['Node Type'], scan['Index Name']) == (kind, 't_id')
            assert scan['Actual Rows'] == q['sizes'][key-1] and scan['Actual Loops'] == 1
            assert scan.get('Scan Direction') == 'Forward'
            if kind == 'Index Only Scan':
                assert scan['Heap Fetches'] == 0


def observe(x):
    """Run times in microseconds, grouped by chronological restart pair."""
    q = x['params']
    z, cnt = defaultdict(list), Counter()
    assert 'LOAD' not in x['probe'] and 'EXPLAIN' not in x['probe']
    assert len(x['parts']) == 4 and q['order'] == q['order'][::-1]
    reference = None
    for b, part in enumerate(x['parts']):
        v, half = part['v'], b//2
        history = []
        for label, doc in zip(x['labels'], part['plans'], strict=True):
            rep, mode, form, key, n = label
            u = doc['Plan']
            if not key:
                size = len(q['sizes'])
                assert u['C'] + u['G'] == size
                assert (u['C'] >= 5 if mode == 'auto' else
                        u['C'] == size if mode == 'force_custom_plan' else u['G'] == size)
                history.append((u['C'], u['G']))
                if rep >= 0:
                    cnt[v, mode, form, u['G']] += 1
            else:
                assert u['ns'] > 0 and u['n'] == n
                if rep >= 0:
                    z[v, mode, form, half, rep].append(dict(k=key, n=n, pe=u['ns']/1000))
        if reference is None:
            reference = history
        assert history == reference, (q['tag'], b, 'plan cache counts changed')
    assert len(z) == 4 * len(MODES) * len(queries(q)) * q['runs']
    assert all(sorted(u['k'] for u in rr) == list(range(1, 9)) for rr in z.values())
    return z, cnt


def cases():
    for tag, x in t.cases('jointleaf_other', jobs, render):
        yield tag, x, *observe(x)


def prices(x, z, v, mode, form, band='all', half=None):
    """Median of round totals in microseconds, excluding warmup."""
    lo, hi = BANDS[band]
    return median(sum(u['pe'] for u in z[v, mode, form, h, r] if lo <= u['k'] <= hi)
                  for h in (range(2) if half is None else [half])
                  for r in range(x['params']['runs']))


def totals(xs):
    """Sums of table medians, with both order halves for sensitivity checks."""
    for form in ('count', 'rows'):
        for mode in MODES:
            for band in BANDS:
                for half in (None, 0, 1):
                    rows = [(tag, *(prices(x, z, v, mode, form, band, half) for v in NAMES))
                            for tag, x, z, _ in xs]
                    a, b = (sum(row[j] for row in rows) for j in (1, 2))
                    yield (form, mode, band, half, round(a, 2), round(b, 2), round(b/a, 4),
                           sum(y < x for _, x, y in rows),
                           max((round(y/x, 4), tag) for tag, x, y in rows))


if __name__ == '__main__':
    if '--guest' in sys.argv:
        if '--plans' in sys.argv:
            t.guest(jobs, explain)
        else:
            exec(inspect.getsource(live.guest), globals())
            guest()
    else:
        for row in totals(list(cases())):
            print(*row)
