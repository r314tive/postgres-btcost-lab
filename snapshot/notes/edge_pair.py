"""Exact physical twin witness. 8 KiB PostgreSQL, measured index prices."""
import sys,random
from fractions import Fraction as F
from collections import Counter
if __package__:
    from . import edge_replay as e
else:
    import edge_replay as e
c,t=e.c,e.t
NAMES=['base','bmshrink','bmflip','bmleaf','bmturn','bmends','bmagree']
RULES={'L':('p BETWEEN 4 AND 13',1570),
       'R':('p BETWEEN 14 AND 1583 AND s=157',0),
       'Z':('p BETWEEN 14 AND 25 AND s>27 OR p=26 AND s BETWEEN 28 AND 37',0),
       'D':('p BETWEEN 14 AND 25 AND s>27 OR p=26 AND s BETWEEN 28 AND 36 OR p=14 AND s=1',1),
       'S':('p BETWEEN 15 AND 1583 AND s=157 OR p=14 AND s=1',1),
       'T':('p BETWEEN 4 AND 13 OR p=2',1727),
       'F':('p BETWEEN 2 AND 13',1884)}
AUX="""SELECT json_agg(ARRAY[split_part(substr(ctid::text,2),',',1)::int,
                 rtrim(split_part(ctid::text,',',2),')')::int,(a='00000001')::int,(id=1)::int]
                 ORDER BY ctid) AS tids FROM t WHERE id=1 OR a='00000001'"""
def jobs():
    for k in ('D','S','L','R','Z','T','F'):
        tag='b8-'+k
        vs=NAMES[:];random.Random(k+'price').shuffle(vs)
        yield tag,dict(c.params(dict(tag=tag,block=8,suite='twin',world=k)),order=vs)
def setup(q):
    k=q['world']
    a,j=RULES[k]
    last={'F':'false','T':'p=1587'}.get(k,'p>=1586')
    return rf"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
SET maintenance_work_mem='64MB';
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text) WITH (autovacuum_enabled=false,parallel_workers=0);
INSERT INTO t SELECT i,1,lpad(i::text,8,'0'),'' FROM generate_series(1001,4140) i ORDER BY hashint8(i),i;
ANALYZE t;
INSERT INTO t SELECT CASE WHEN p BETWEEN 2 AND 13 OR p BETWEEN 1584 AND 1585
          OR p BETWEEN 14 AND 1583 AND s<=27 THEN 1 ELSE 2 END,
          1,CASE WHEN p<=1 OR {last} OR {a} THEN '00000001' ELSE '00000002' END,''
          FROM generate_series(0,1587) pages(p) CROSS JOIN generate_series(1,157) slots(s)
          ORDER BY p,s;
CREATE INDEX t_a ON t(a) WITH(deduplicate_items=off,fillfactor=90);
CREATE INDEX t_by_id ON t(tenant_id,id) WITH(deduplicate_items=off,fillfactor=90);
VACUUM (FREEZE,PARALLEL 0) t;
SELECT 1 / ((count(*)=252456 AND count(*) FILTER(WHERE a='00000001')=2198
AND count(*) FILTER(WHERE id=1)=44588 AND count(*) FILTER(WHERE a='00000001' AND id=1)={j}
AND pg_relation_size('t')=1608*8192)::int) AS verified FROM t \gset
"""
def render(q):
    return setup(q)+c.load_hook(),*e.h.h.trace(*c.sql(q,{'Q':("'00000001',1",RULES[q['world']][1])},mem=(16384,)))
def cases():
    for tag,x in t.cases('edge_pair',jobs,render):
        assert x['aux_query']==AUX
        z=e.summary(x)
        e.h.h.annotate(z,z)
        rows=x['aux']['tids']
        a=[(b,o)for b,o,f,g in rows if f]
        i=[(b,o)for b,o,f,g in rows if g]
        assert len(a)==2198 and len(i)==44588
        assert all(20<=b<=1607 and 1<=o<=157 for b,o,_,_ in rows)
        q=x['params']['world']
        both=set(a)&set(i)
        assert len(both)==RULES[q][1]
        if q in 'DS':assert both=={(34,1)}
        d={arm:z['base',16384,'Q',arm] for arm in c.CTRL}
        for arm,ts in [('ba',a),('bi',i),('ai',both),('ia',both)]:
            assert d[arm]['heap']==len({b for b,o in ts})and not d[arm]['lossy']
        assert d['ba']['b']==d['a']['b'] and d['bi']['b']==d['i']['b']
        for v in ('bmends','bmagree'):
            for col,n,m,*rest in z[v,16384,'Q','native']['edges']:
                ts=i if col else a
                assert rest[:8]==[*ts[0],*ts[int(n)-1],*ts[-int(m)],*ts[-1]]
        yield q,x,z,a,i
def report(xs):
    for k,x,z,a,i in xs:
        r=z['bmends',16384,'Q','native']
        print(k,r['prices'],r['edges'],r['merges'][:1])
        print([(v,z[v,16384,'Q','native']['path'],z[v,16384,'Q','native']['b'])for v in NAMES])
    obs={k:z['bmends',16384,'Q','native']for k,x,z,a,i in xs}
    for l,r in ('DS','ZR','LR','TR','FR'):
        a,b=obs[l],obs[r]
        targets={arm:(F(a['prices'][arm],a['best']),F(b['prices'][arm],b['best']))for arm in c.CTRL}
        worst=min(max(pair)for pair in targets.values())
        print(l,r,'pure',worst,float(worst))
        for arm,(u,v)in targets.items():
            assert (u>=1 and v>=targets['a'][1]) or (u>=targets['ai'][0] and v>=1)
        w,y=targets['ai'][0],targets['a'][1]
        p=(w-1)/(w+y-2)
        print('P(A)',p,'mixed',p+(1-p)*w,float(p+(1-p)*w))
if __name__=='__main__':
    if '--guest'in sys.argv:e.guest(jobs,render,AUX)
    else:report(list(cases()))
