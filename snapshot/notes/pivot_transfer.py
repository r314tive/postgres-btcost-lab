"""Fixed post-development matrix. Compare opposite tails outside the geometric witness."""
import sys,random
if __package__:
    from . import batch as h
else:
    import batch as h
c,t=h.c,h.t
NAMES=['base','bmfloor','bmcharge','bmweight']
# block, width, leading key count, short, tail, overlap, dedup, incremental, skew, scatter
DESIGN=[
(8,19,1,1493,78223,0,True,True,'even',True),
(32,8,1,2401,186337,59,False,False,'even',False),
(32,57,1,5519,90301,0,True,False,'even',True),
(8,12,11,811,67303,601,True,False,'even',False),
(32,89,37,1777,41141,0,False,True,'even',True),
(8,43,23,427,94421,1,True,True,'hide',False),
(32,104,97,301,136687,0,True,False,'hide',True),
(8,60,61,163,52213,87,False,False,'skew',True)]
def jobs():
    for idx,(block,w,k,m,n,j,dedup,incremental,skew,scatter) in enumerate(DESIGN):
        for side in ('L','R'):
            tag=f'b{block}-g{idx}-{side}'
            vs=NAMES[:]; random.Random('transfer'+tag).shuffle(vs)
            yield tag,dict(c.params(dict(tag=tag,k=k,block=block,width=w,n=n,m=m,j=j,world=side,
                        dedup=dedup,incremental=incremental,skew=skew,scatter=scatter,suite=skew)),order=vs)
def fixture(q):
    m,n,j,k,w=[q[h]for h in ('m','n','j','k','width')]
    dedup='on' if q['dedup']else 'off'
    first='1' if k==1 else f'CASE WHEN i%3=0 THEN 1 ELSE 2+i%{k-1} END'
    other=f'1+i%{k}'
    if q['skew']=='hide':other=f'2+i%{k-1}'
    if q['skew']=='skew':other=first
    order='hashint8(i+853),i'if q['scatter']else'i'
    indexes=f"""CREATE INDEX t_a ON t(a) WITH(deduplicate_items={dedup});
CREATE INDEX t_by_id ON t(tenant_id,id) WITH(deduplicate_items={dedup});"""
    old=8192
    size=n+2*m-j
    return rf"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text) WITH (autovacuum_enabled=false,parallel_workers=0);
INSERT INTO t SELECT i,{first},lpad(i::text,{w},'0'),'' FROM generate_series(1001,{1000+old}) i ORDER BY hashint8(i),i;
{indexes if q['incremental']else ''}
ANALYZE t;
INSERT INTO t SELECT CASE WHEN g=1 THEN 2 ELSE 1 END,{other},lpad((CASE WHEN g=2 THEN 2 ELSE 1 END)::text,{w},'0'),''
FROM (SELECT i,CASE WHEN i<={j} THEN 0 WHEN i<={m} THEN 1 WHEN i<={2*m-j} THEN 2 ELSE {1 if q['world']=='L'else 2} END g
      FROM generate_series(1,{size}) i) r ORDER BY {order};
{''if q['incremental']else indexes}
VACUUM (FREEZE,PARALLEL 0) t;
SELECT 1 / ((count(*)={old+size} AND count(*) FILTER(WHERE a=lpad('1',{w},'0'))={m+(n if q['world']=='L'else 0)}
AND count(*) FILTER(WHERE id=1)={m+(n if q['world']=='R'else 0)}
AND count(*) FILTER(WHERE a=lpad('1',{w},'0') AND id=1)={j})::int) AS verified FROM t \gset
SELECT 1 / ((pg_total_relation_size('t'::regclass)<110000000)::int) AS size_ok \gset
"""
def render(q):
    w=q['width']
    args={'Q':(f"lpad('1',{w},'0'),1",q['j']),'rare':(f"lpad('1001',{w},'0'),1001",1)}
    return fixture(q)+c.load_hook(),*h.trace(*c.sql(q,args,mem=(16384,)))
def cases():
    for tag,x in t.cases('pivot_transfer',jobs,render):
        z=h.summary(x)
        h.annotate(z,z)
        yield tag,x,z
def report(xs):
    h.report(xs)
    for k in ('Q','rare'):
        for v in NAMES:
            rs=[z[v,16384,k,'native']for tag,x,z in xs]
            print(k,v,len(rs),*[sum(r[key]for r in rs)for key in ('b','plan_b','total_b','best')],
                  max((h.Fraction(r['b'],r['best']),r['tag'],r['path'])for r in rs),sum(r['b']==r['best']for r in rs))
    for tag,x,z in xs:
        print(tag,[(z[v,16384,'Q','native']['path'],z[v,16384,'Q','native']['b'])for v in NAMES],z['base',16384,'Q','native']['best'])
if __name__=='__main__':
    if '--guest'in sys.argv:h.guest(jobs,render)
    else:report(list(cases()))
