"""Two identical-stat worlds on a single relation, plus a bounded
one-statement fallback. Counted planning and execution. All values are
synthetic, C collation, built-in text equality, integer id.
"""
import sys
from pathlib import Path
from statistics import median
if __package__:from . import prefix_alias as a
else:import prefix_alias as a
t=a.c.t
NAMES=['base','btmiss']
def jobs():
    for tag,q in a.jobs():
        if not q['hot']:
            yield tag[:-3],dict(q,tag=tag[:-3],order=NAMES.copy(),reps=5)
            if tag=='alias-b8-k47-g0':
                yield 'demo',dict(q,tag='demo',order=NAMES.copy(),reps=1)
NATIVE="SELECT id FROM t WHERE a = $1 AND id = $2"
IDSQL="SELECT id FROM t WHERE id = $2 AND (CASE WHEN a IS NULL THEN NULL ELSE a END) = $1"
def adapt(n):
    return f"""WITH first_rows AS MATERIALIZED
  (SELECT id FROM t WHERE a = $1 LIMIT {n}),
retry AS MATERIALIZED
  (SELECT count(*) = {n} AS needed FROM first_rows)
SELECT id FROM first_rows WHERE id = $2 AND NOT (SELECT needed FROM retry)
UNION ALL
{IDSQL}
  AND (SELECT needed FROM retry)"""
QUERIES={'native':NATIVE,'adaptive':adapt(2),'id':IDSQL}
HEADER=r"""-- PostgreSQL 20devel 9a96fa1fb5bb. psql -X -qAt in a disposable database.
-- C locale. Same table and query values, old ANALYZE, two new groups.
-- Per world: stats, native plan, two-row fallback, id path.
\set ON_ERROR_STOP on
SELECT 'pair_'||pg_backend_pid()||'_'||pg_current_xact_id()::text AS lab \gset
CREATE SCHEMA :"lab";
SET search_path = :"lab", pg_catalog;
SELECT rpad('qqqq',985,'x') AS qa \gset
"""
CAT="""SELECT json_build_array(json_build_object('Plan',json_build_object(
   'stats',(SELECT json_object_agg(attname,to_jsonb(s)) FROM pg_stats s
        WHERE schemaname=current_schema() AND tablename='t' AND NOT inherited),
   'files',(SELECT json_object_agg(relname,
   json_build_array(oid,relpages,reltuples,relallvisible,pg_relation_size(oid)))
   FROM pg_class WHERE relnamespace=current_schema()::regnamespace AND relkind IN ('r','i')),
   'matches',(SELECT count(*)FROM t WHERE a=:'qa'),
   'idrows',(SELECT count(*)FROM t WHERE id=12345))));
"""
def build(q,reps):
    lines=[HEADER];labels=[]
    for h in (0,1):
        load=a.render(dict(q,hot=h,reps=5))[0]
        if not h:
            lines+=[load[:load.index('INSERT INTO t')],"CREATE INDEX t_by_id ON t (tenant_id, id);"]
        lines+=["BEGIN ISOLATION LEVEL REPEATABLE READ;","TRUNCATE t;",
                load[load.index('INSERT INTO t'):].replace('VACUUM ANALYZE','ANALYZE'),CAT]
        labels.append([h,'catalog',0])
        for k,query in QUERIES.items():
            lines+=['-- '+k,'PREPARE probe(text,bigint) AS '+query+';',
                    r"EXECUTE probe(:'qa',12345) \gset hit_",
                    r"SELECT 1 / ((:'hit_id'::bigint=12345)::int) AS checked \gset"]
            for i in range(reps):
                lines+=["EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) EXECUTE probe(:'qa',12345);"]
                labels.append([h,k,i])
            lines+=['DEALLOCATE probe;']
        lines+=['ROLLBACK;']
    lines+=['DROP TABLE :"lab".t;','RESET search_path;','DROP SCHEMA :"lab";',
            'RESET random_page_cost;','RESET plan_cache_mode;']
    return '\n'.join(lines)+'\n',labels
def script():return build(dict(jobs())['alias-b8-k47'],1)[0]
def render(q):
    sql,labels=build(q,q['reps'])
    return 'CREATE TABLE t (i integer); INSERT INTO t VALUES (1); ANALYZE t;\n',sql,labels
def cases():
    from collections import defaultdict
    for tag,x in t.cases('prefix_adapt',jobs,render):
        f=defaultdict(list);m={}
        for part in x['parts']:
            v=part['v']
            for (h,k,i),doc in zip(x['labels'],part['plans'],strict=True):
                z=doc['Plan']
                if k=='catalog':
                    m[v,h]=z
                else:
                    path,b,n=t.metric(doc)
                    assert n==1 and b>0
                    active=[node['Index Name']for node in t.nodes(z)if 'Index Name'in node and node['Actual Loops']>0]
                    f[v,h,k].append((b,active,z['Total Cost'],doc['Execution Time'],doc['Planning Time']))
        yield tag,x,f,m
def report(xs):
    for tag,x,f,m in xs:
        for v in NAMES:
            print(tag,v,[(m[v,0][k]==m[v,1][k])for k in ('stats','files')],
              [[f[v,h,k][0][:2]for k in QUERIES]for h in (0,1)])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
