"""Physical equality hits versus visible matches, in a single trial database.

Run on the host from work/next (after provisioning peek.patch on the guest):
    from notes import look_dead as lab
    import statsbench_run
    statsbench_run.run(lab, "look_dead", ("triallab", "routing", "look_dead"))

Offline: python3 -B notes/look_dead.py

The retained arm deletes inside the measuring backend, then rolls back.
These are own, uncommitted deletes, not an old snapshot held by another
session. TIDs cannot be removed as globally dead during the measurements.
VACUUM changes pg_class estimates as well as physically cleaning indexes.
Never equate a change in the price alone with a count of retained TIDs.
"""
import sys
from collections import defaultdict
from fractions import Fraction

if __package__:
    from . import triallab as t, routing
else:
    import triallab as t, routing

NAMES = ['base', 'peek']
PREFIX = 'look_dead'
STAGES = ('stale', 'retained', 'cleanup')
DESIGN = ((8, 320, 1), (32, 968, 1), (8, 280, 45), (8, 1000, 225))
ARMS = ('key', 'id', 'custom', 'generic')
# label, a's unpadded number, id, result rows in all three stages
KEYS = (('target', 15001, 19500, 1),    # survivor at the end of the run
        ('gone', 19501, 9000, 0),       # 4500 -> 0 visible, cheap id
        ('crossed', 19501, 24001, 0),   # identical a, 4500 live id candidates
        ('mirror', 24001, 24001, 1),    # singleton a, same heavy id
        ('old', 9000, 9000, 1),
        ('absent', 39999, 9000, 0))
EXPLAIN = 'EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) '
DELETE = 'DELETE FROM t WHERE id BETWEEN 15001 AND 24000 AND id <> 19500;'
VACUUM = 'VACUUM (INDEX_CLEANUP ON, TRUNCATE OFF) t;'


def jobs():
    for i, (block, width, k) in enumerate(DESIGN):
        for j, stage in enumerate(STAGES):
            tag = f'b{block}-w{width}-k{k}-{stage}'
            yield tag, dict(tag=tag, block=block, width=width, k=k, stage=stage,
                            order=NAMES[::1 if (i+j) % 2 == 0 else -1])


def fixture(p):
    w, k = p['width'], p['k']
    # The first 15k rows have distinct a and id. Append two physical runs
    # of identical text keys and one opposing group sharing id. No ANALYZE
    # after growth, not even for cleanup. The mirror keeps the high pages.
    sql = rf"""CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text) WITH (autovacuum_enabled=false);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN,ALTER COLUMN pad SET STORAGE PLAIN;
SELECT setseed(.169) \g /dev/null
INSERT INTO t SELECT i,1+(i-1)%{k}, rpad(lpad(i::text,6,'0'),{w},'q'),repeat('x',980)
    FROM generate_series(1,15000) i ORDER BY random(),i;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
ALTER TABLE t ALTER COLUMN a SET STATISTICS 200;
ANALYZE t;
INSERT INTO t SELECT i,1+(i-1)%{k},rpad('015001',{w},'q'),repeat('x',980)
    FROM generate_series(15001,19500) i ORDER BY i;
INSERT INTO t SELECT i,1+(i-1)%{k},rpad('019501',{w},'q'),repeat('x',980)
    FROM generate_series(19501,24000) i ORDER BY i;
INSERT INTO t SELECT 24001,1+(i-1)%{k},rpad(lpad(i::text,6,'0'),{w},'q'),repeat('x',980)
    FROM generate_series(24001,28500) i ORDER BY i;
{VACUUM}
"""
    if p['stage'] == 'cleanup':
        sql += DELETE + '\n' + VACUUM + '\n'
    return sql


def visible(stage):
    return (4500, 4500) if stage == 'stale' else (1, 0)


def render(p):
    w, stage = p['width'], p['stage']
    assert stage in STAGES
    live, gone = visible(stage)
    lines, labels = ['BEGIN;'], []
    if stage == 'retained':
        lines.append(DELETE)
    # Do this inside the same transaction and snapshot history as the probes.
    lines.append(rf"""SELECT 1 / ((count(*)={19500+live+gone}
      AND count(*) FILTER (WHERE a=rpad('015001',{w},'q'))={live}
      AND count(*) FILTER (WHERE a=rpad('019501',{w},'q'))={gone}
      AND count(*) FILTER (WHERE id=24001)=4500
      AND count(*) FILTER (WHERE id=19500 AND a=rpad('015001',{w},'q'))=1
      AND count(*) FILTER (WHERE id=24001 AND a=rpad('024001',{w},'q'))=1
      AND count(*) FILTER (WHERE id=9000 AND a=rpad('009000',{w},'q'))=1
      AND count(*) FILTER (WHERE a=rpad('039999',{w},'q'))=0)::int) AS data_ok FROM t \gset""")
    for arm in ARMS:
        custom = arm == 'custom'
        mode = 'custom' if custom else 'generic'
        lines.append(f'SET LOCAL plan_cache_mode = force_{mode}_plan;')
        prepare = 'PREPARE isolated(text,bigint) AS ' + routing.statement(arm) + ';'
        for key, g, i, _ in KEYS:
            call = f"EXECUTE isolated(rpad('{g:06d}',{w},'q'),{i})"
            # Warm an independent statement. Measure construction (rep 0)
            # as well as reuse/replanning (reps 1,2). No carryover by key.
            lines += [prepare, call + r' \g /dev/null', 'DEALLOCATE isolated;', prepare]
            for rep in range(3):
                lines.append(EXPLAIN + call + ';')
                labels.append([arm, key, rep])
            lines += [rf"""SELECT 1 / ((count(*)=1 AND max(generic_plans)={0 if custom else 3}
                AND max(custom_plans)={3 if custom else 0})::int) AS mode_ok
                FROM pg_prepared_statements WHERE name='isolated' \gset""", 'DEALLOCATE isolated;']

    # Independent visibility diagnostic after the main probes. Count heap
    # fetches of an index-only scan on deleted pages, including invisible
    # rows. No extension, prepared transaction or external horizon needed.
    lines += ['SET LOCAL plan_cache_mode = force_generic_plan;',
              'PREPARE seen(text) AS SELECT a FROM t WHERE a=$1;']
    for key, g in [('target', 15001), ('gone', 19501)]:
        lines.append(EXPLAIN + f"EXECUTE seen(rpad('{g:06d}',{w},'q'));")
        labels.append(['visibility', key, 0])
    lines += ['DEALLOCATE seen;', 'ROLLBACK;']
    return fixture(p), '\n'.join(lines) + '\n', labels


def read_plan(doc):
    path, b, n = t.metric(doc)
    planning = doc['Planning']
    pb = sum(planning[which+' '+op+' Blocks'] for which in ('Shared', 'Local')
             for op in ('Hit', 'Read'))
    return dict(path=path, b=b, n=n, cost=doc['Plan']['Total Cost'], plan_b=pb,
                total_b=b+pb, planning_ms=doc['Planning Time'],
                execution_ms=doc['Execution Time'])


def summarize(x):
    stage = x['params']['stage']
    stats = {r['attname']: r for r in x['stats']}
    assert all(stats[k]['n_distinct'] == -1 and stats[k]['most_common_freqs'] is None
               for k in ('a', 'id'))
    expected = {key: n for key, _, _, n in KEYS}
    cardinalities = dict(zip(('target', 'gone'), visible(stage)))
    raw, diag = defaultdict(list), {}
    for part in x['parts']:
        v = part['v']
        for (arm, key, rep), doc in zip(x['labels'], part['plans']):
            r = read_plan(doc)
            if arm == 'visibility':
                plan = doc['Plan']
                assert r['n'] == cardinalities[key] and r['path'] == 't_a'
                assert plan['Node Type'] == 'Index Only Scan'
                h = plan['Heap Fetches']
                if stage == 'retained':
                    assert h == 4500, (v, stage, key, h)
                elif stage == 'cleanup':
                    assert h <= cardinalities[key], (v, stage, key, h)
                diag[v, key] = (r['n'], h)
                continue
            assert r['n'] == expected[key] and r['b'] > 0
            if arm in ('key', 'id'):
                assert r['path'] == ('t_a' if arm == 'key' else 't_by_id')
            rows = raw[v, key, arm]
            assert len(rows) == rep
            rows.append(r)
    assert len(diag) == 4 and len(raw) == len(NAMES)*len(KEYS)*len(ARMS)
    result = {}
    for k, rows in raw.items():
        assert len(rows) == 3
        assert len({(r['path'], r['b'], r['cost']) for r in rows}) == 1, (k, rows)
        # Preserve both repeats if catalog work differs. Use rep 2 for the
        # steady point rather than selecting whichever looked cheaper.
        result[k] = dict(rows[2], first_plan_b=rows[0]['plan_b'], reps=rows)
    for key in expected:
        for arm in ('key', 'id'):
            assert result['base', key, arm]['b'] == result['peek', key, arm]['b']
        for v in NAMES:
            best = min(result[v, key, arm]['b'] for arm in ('key', 'id'))
            for arm in ('custom', 'generic'):
                r = result[v, key, arm]
                r.update(best=best, ratio=Fraction(r['b'], best))
    return result, diag


def cases():
    stats = {}
    for tag, x in t.cases(PREFIX, jobs, render):
        group = tag.rsplit('-', 1)[0]
        assert stats.setdefault(group, x['stats']) == x['stats']
        yield tag, x, *summarize(x)


def audit():
    totals = defaultdict(list)
    for tag, x, z, diag in cases():
        print(tag, 'visible/heap fetches', diag)
        for key, *_ in KEYS:
            controls = [z['base', key, a]['b'] for a in ('key', 'id')]
            details = []
            for arm in ('custom', 'generic'):
                for v in NAMES:
                    r = z[v, key, arm]
                    totals[v, arm].append((tag, key, r))
                    details.append((v, arm, r['path'], r['b'], r['first_plan_b'], r['plan_b']))
            print(' ', key, 'key/id', controls, 'path,B,initial P,warm P', *details)
    for pair, rows in totals.items():
        print(pair, len(rows), 'sum B, best, initial P, warm P, B+warm P',
              *(sum(r[f] for _, _, r in rows) for f in ('b', 'best', 'first_plan_b', 'plan_b', 'total_b')),
              'max B/best', max((r['ratio'], tag, key) for tag, key, r in rows))


if __name__ == '__main__':
    if '--guest' in sys.argv:
        t.guest(jobs, render)
    else:
        audit()
