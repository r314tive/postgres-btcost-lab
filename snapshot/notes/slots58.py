"""Can an MCV budget omit a frequent key amid a tail of singletons?"""
import sys,statistics
from collections import Counter
if __package__:
    from . import mixbench as m
else:
    import mixbench as m
b=m.b
NAMES=['base','wideall','widecap','bytecap']
STEP=m.STEP.replace(":'qa'::text) AS mcv_index","CASE WHEN p.attname='s' THEN left(:'qa',6) ELSE :'qa'::text END) AS mcv_index")
STEP+=r"""EXPLAIN (FORMAT JSON) SELECT id FROM t WHERE a=:'qa';
"""
def jobs():
    # A and B have identical marginal frequencies. Change the probed group's tie rank.
    for tag in ('first','last'):
        order=NAMES if tag=='first' else NAMES[2:]+NAMES[:2]
        yield tag,dict(tag=tag,n=50000,width=1090,block=32,reps=12,target=100,order=order+order[::-1])
def fixture(p):
    major='(i-1)/700' if p['tag']=='first' else '57-(i-1)/700'
    return rf"""SET synchronous_commit=on;
CREATE TABLE t(id bigint,tenant_id int,a text,s text) WITH (autovacuum_enabled=false);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN;
SELECT setseed(0.362) \g /dev/null
INSERT INTO t SELECT i,1+(i-1)%120,rpad(s,1090,'x'),s
FROM (SELECT i,lpad((CASE WHEN i<=40600 THEN {major} ELSE i-40543 END)::text,6,'0') s
      FROM generate_series(1,50000) i) q ORDER BY random(),i;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
VACUUM (ANALYZE) t;
SELECT 1 / ((count(*) FILTER(WHERE f=700)=58 AND count(*) FILTER(WHERE f=1)=9400
  AND sum(f)=50000 AND bool_and(octet_length(a)=1090))::int) AS verified
  FROM (SELECT a,count(*) f FROM t GROUP BY a) h \gset
"""
def cases():
    yield from b.cases(jobs,NAMES,fixture,STEP,'slots58')
def audit():
    for tag,p,groups in cases():
        for v,rows in groups.items():
            n={'base':0,'wideall':58,'widecap':15,'bytecap':29}[v]
            for r in rows:
                a,s=r['a'],r['s']
                assert a['mcv']==n and s['mcv']==58 and s['mcv_index'] in range(1,59)
                assert a['mcv_index']==(s['mcv_index'] if s['mcv_index']<=n else None)
                if v=='bytecap':assert a['mbytes']==29*1094 and a['hbytes']<=32768
                r['f']=r['estimate']['Plan']['Plan Rows']
            print(tag,v,Counter((bool(r['a']['mcv_index']),r['path'],r['b']) for r in rows),
                  [(i,min(g),max(g)) for i in (0,1) if (g:=[r['f'] for r in rows if bool(r['a']['mcv_index'])==i])])
if __name__=='__main__':
    if '--guest' in sys.argv:b.guest(jobs,NAMES,fixture,STEP,True)
    else:audit()
