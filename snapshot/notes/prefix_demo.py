"""Standalone psql replay of t001744 with three prefix plans and one MCV check."""
from pathlib import Path
import sys

if __package__:
    from . import triallab as t
else:
    import triallab as t
    if Path(__file__).parent.name == 'notes':
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wide_sweep

NAMES = ['base', 'project', 'btmissonly', 'btmiss']
P = dict(family='wide', n=12000, distinct=19, seed=.53407309, width=1020,
         layout='sorted', stats='stale', mode='custom', rpc=4, vacuum=True, extra=False)
LABELS = [['catalog'], ['prefix'], ['prefix_force_t_u'], ['prefix_force_t_by_id']]


def jobs():
    yield 't001744', dict(tag='t001744', block=8, order=NAMES.copy(), p=P.copy())


HEADER = """-- Run with psql -X -qAt -f prefix-repro.sql in a fresh scratch database.
-- PostgreSQL 20devel 9a96fa1fb5bb, 8 KiB pages, C locale, default CPU costs.
-- Autocommit is required. Each invocation creates a private schema.
-- Output in order: catalog and counts, normal plan, U only, I only.
"""
CHECK = r"""
-- The old MCV list covers all five groups seen by ANALYZE. Our key is new.
SELECT n_distinct::int AS d, cardinality(most_common_freqs) AS k,
       (SELECT sum(f::float8) FROM unnest(most_common_freqs) AS u(f)) AS mass,
       :'qa' = ANY(most_common_vals::text::text[]) AS hit,
       round(most_common_freqs[1]::float8 * 3000)::int AS largest
FROM pg_stats WHERE schemaname=:'lab' AND tablename='t'
  AND attname='a' AND NOT inherited \gset old_
SELECT count(*) AS n, count(DISTINCT a) AS d, count(*) FILTER (WHERE a=:'qa') AS m
FROM t \gset now_
SELECT 1 / ((:old_d=5 AND :old_k=5 AND abs(:old_mass-1)<0.000001
             AND NOT :'old_hit'::boolean AND :old_largest=632
             AND :now_n=12000 AND :now_d=19 AND :now_m=632)::int) AS ok \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
    'old_distinct',:old_d, 'mcv_count',:old_k, 'mcv_mass',:old_mass,
    'key_in_mcv',:'old_hit'::boolean, 'largest_old_group',:old_largest,
    'n',:now_n, 'distinct',:now_d, 'matches',:now_m, 'id',12000,
    'catalog_rows',(SELECT json_object_agg(relname,reltuples)
      FROM pg_class WHERE relnamespace=:'lab'::regnamespace AND relkind IN ('r','i')))));
"""


def script():
    # Keep the original table, index build order, checked bindings and warm-ups.
    # The sorted ordering has no random() call and needs no seed or /dev/null.
    s = wide_sweep.render(P)
    head = s[:s.index('PREPARE sweep_lookup')]
    head = ''.join(line for line in head.splitlines(True) if not line.startswith('SELECT setseed('))
    head = head.replace('a AS qa, b AS qb, c AS qc', 'a AS qa')
    by_id, rest = s[s.index('CREATE INDEX t_by_id'):].split('\n', 1)
    native, u, x, i = rest.split('BEGIN;\n')
    assert all(r'\echo CASE '+name in section for section, name in zip(
        (native, u, x, i), ('prefix', 'prefix_force_t_u', 'prefix_force_t_x', 'prefix_force_t_by_id')))
    plans = native + '\nBEGIN;\n' + u + '\nBEGIN;\n' + i
    # The triallab stream contains only one-element JSON arrays.
    return HEADER + head + by_id + '\n' + CHECK + '\n' + plans.replace(r'\echo CASE ', '-- ')


def render(q):
    assert q['p'] == P and q['block'] == 8
    # triallab snapshots public.t between runs. The demo owns a different schema.
    setup = 'CREATE TABLE t (i integer); INSERT INTO t VALUES (1); ANALYZE t;\n'
    return setup, script(), LABELS


def check(part):
    info, native, u, i = part['plans']
    a = info['Plan']
    assert a['old_distinct'] == a['mcv_count'] == 5 and abs(a['mcv_mass']-1) < 1e-6
    assert a['key_in_mcv'] is False and a['largest_old_group'] == a['matches'] == 632
    assert a['n'] == a['id'] == 12000 and a['distinct'] == 19
    assert set(a['catalog_rows']) == {'t', 't_u', 't_x', 't_by_id'}
    rows = []
    for doc in (native, u, i):
        path, b, count = t.metric(doc)
        assert count == 1 and b > 0
        rows.append((path, b, doc['Plan']['Total Cost']))
    assert rows[1][0] == 't_u' and rows[2][0] == 't_by_id'
    assert u['Plan'].get('Rows Removed by Filter') == 631
    assert i['Plan'].get('Rows Removed by Filter', 0) == 0
    return a, rows


def cases():
    assert Path(__file__).with_name('prefix-repro.sql').read_bytes() == script().encode()
    for tag, x in t.cases('prefix_demo', jobs, render):
        for part in x['parts']:
            a, rows = check(part)
            print(tag, part['v'], a, rows)
        yield tag, x


if __name__ == '__main__':
    if '--guest' in sys.argv:
        t.guest(jobs, render)
    else:
        list(cases())
