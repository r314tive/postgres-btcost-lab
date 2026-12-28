"""Two self-contained SQL witnesses in private schemas."""
import sys
from pathlib import Path
if __package__:from . import refresh_compare as r
else:import refresh_compare as r
t=r.t
NAMES=r.NAMES
def jobs():
    for _,q in r.jobs():
        if not q['fresh']and q['pair']in (3,4):
            tag='pair'+str(q['pair'])
            yield tag,dict(q,tag=tag,order=NAMES.copy())
def render(q):
    lines=[r"""-- PostgreSQL 20devel 9a96fa1fb5bb. C locale, 8 KiB. Only use a fresh scratch database.
-- psql -X -qAt -f thisfile.sql. Seven bindings, in both orders, then forward again.
\set ON_ERROR_STOP on
SELECT 'cost_refresh_'||pg_backend_pid()||'_'||pg_current_xact_id()::text AS lab \gset
CREATE SCHEMA :"lab";
SET search_path=:"lab",pg_catalog;""",r.f.load(q),'SET plan_cache_mode=auto;']
    labels=[]
    for key,_,_,_ in r.keys(q):
        name=key if key!='known'else 'old1'
        lines.append(f"SELECT rpad('{name}',985,'x') AS v_{key} \\gset")
    for fresh in (0,1):
        if fresh:lines.append('ANALYZE t;')
        lines.append('PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;')
        for i in range(3):
            for name,key,ident,n in r.keys(q)[::1-2*(i%2)]:
                lines+=['-- '+name+(' refreshed'if fresh else' stale'),
                    f"EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe(:'v_{name}',{ident});"]
                labels.append([fresh,i,name,n])
        lines.append('DEALLOCATE probe;')
    lines+=['DROP TABLE :"lab".t;','RESET search_path;','DROP SCHEMA :"lab";']
    return 'CREATE TABLE t (i integer); INSERT INTO t VALUES (1); ANALYZE t;\n','\n'.join(lines)+'\n',labels
def cases():
    refs={(x['params']['pair'],x['params']['fresh']):c for _,x,z,c,u in r.cases()}
    for tag,x in t.cases('refresh_demo',jobs,render):
        q=x['params']
        for part in x['parts']:
            v=part['v']
            for (fresh,i,key,n),doc in zip(x['labels'],part['plans'],strict=True):
                path,b,count=t.metric(doc);p=doc['Plan']
                assert n==count and b>0
                if i==2:
                    got=path,b,p['Total Cost'],p['Node Type']
                    ref=refs[q['pair'],fresh][v,'auto','eq',key][0]
                    yield tag,v,fresh,key,got,ref
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        results=list(cases())
        print(len(results),'stable comparisons, differences',sum(a!=b for *_,a,b in results))
        for row in results:
            if row[-1]!=row[-2]:print(row)
