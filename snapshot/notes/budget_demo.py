"""A short psql demo of the eleventh call on a now-generic plan."""
import sys
from pathlib import Path
if __package__:from . import budget_paths as p
else:import budget_paths as p
t=p.t
NAMES=p.NAMES
def jobs():
    key='budget-b8-k63'
    yield key,dict(dict(p.jobs())[key],order=NAMES.copy())
HEADER=r"""-- PostgreSQL 20devel 9a96fa1fb5bb, 8 KiB, C locale. Run with psql -X -qAt.
-- Use a disposable database. Each line pair below contains EXPLAIN JSON
-- and the cumulative number of custom/generic plans of the statement.
-- Calls 1 and 11 ask for the same absent key. Calls 3 and 7 return two ids.
\set ON_ERROR_STOP on
SELECT 'budget_'||pg_backend_pid()||'_'||pg_current_xact_id()::text AS lab \gset
CREATE SCHEMA :"lab";
SET search_path = :"lab", pg_catalog;
"""
ARM=('adaptive','q2','q8','q32')
def script(q):
    setup,keys=p.params(q)
    lines=[HEADER,setup,'SET plan_cache_mode = auto;']
    labels=[]
    for arm in ARM:
        lines+=['','-- '+arm,'PREPARE probe(text,bigint) AS '+p.ARMS[arm]+';']
        for j,(kind,val,i,n) in enumerate(keys,1):
            assert val==kind.ljust(985,'x')
            lines+=[f"-- {j}. {kind}  ({n} rows)",
                    f"EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(rpad('{kind}',985,'x'),{i});",
                    p.b.COUNT]
            labels+=[[a,'auto',arm,0,kind,n]for a in ('plan','counts')]
        lines+=['DEALLOCATE probe;']
    lines+=['DROP TABLE :"lab".t;','RESET search_path;','DROP SCHEMA :"lab";',
            'RESET random_page_cost;','RESET plan_cache_mode;']
    return '\n'.join(lines)+'\n',labels
def render(q):
    return 'CREATE TABLE t (i integer); INSERT INTO t VALUES (1); ANALYZE t;\n',*script(q)
def cases():
    assert Path(__file__).with_name('budget-repro.sql').read_bytes()==script(next(jobs())[1])[0].encode()
    yield from p.b.cases('budget_demo',jobs,render)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        for tag,x,d in cases():
            for (v,_,k,_),rr in d.items():
                print(v,k,[(r['key'],r['n'],r['scans'],r['b'],r['G'])for r in rr])
