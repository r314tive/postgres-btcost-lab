"""Falsification attempt. Keep table, hit count, tenant, a and returned rows
constant within a fixture. Change only the rank of the target id."""
import random,re,sys
from statistics import median
if __package__:from . import jointleaf_twins as twin
else:import jointleaf_twins as twin
p=twin.p
t=p.t
d=p.d
e=p.e
NAMES=twin.NAMES
def jobs():
    for b,L,k,width in [(8,261,64,140),(32,1051,42,144)]:
        for size in (L//2, 4*L//5, L-1, L,L+1, 11*L//10, 3*L//2, 2*L):
            ranks=[0,1,size//10,size//4,size//2,3*size//4,size-2,size-1]
            tag=f'rank-b{b}-k{k}-rows{size}'
            order=NAMES.copy();random.Random(tag).shuffle(order)
            q=dict(tag=tag,k=k,initial=4*k,n=size*k,width=width,block=b,layout='fan',
                   arms=e.p.ARM,sizes=[310]*8,hook=d.c.LIB,hook_build=d.c.BUILD,L=L,per=size,ranks=ranks,
                   offsets=[i*k-j for j,i in enumerate(ranks)])
            yield tag,dict(p.v.params(q,'rank'),order=order,reps=5,meter=d.PLUGIN[str(b)])
def fixture(q):
    n,w,k=q['n'],q['width'],q['k']
    sql=d.s.init(q)+rf"""DELETE FROM t;
VACUUM (PARALLEL 0) t;
INSERT INTO t SELECT 3100000019::bigint+43*i,1+(i-1)%{k},
    rpad(CASE WHEN ((i-1)%{k}=0 AND (i-1)/{k} IN ({','.join(map(str,q['ranks']))}))
       OR ((i-1)%{k}<>0 AND i-(1+(i-1)/{k})<=302) THEN 's0000001' ELSE 's0000900' END,{w},'x'),
    repeat('z',140)
FROM generate_series(1,{n}) i ORDER BY hashint4(i+147),i;
REINDEX TABLE t;
VACUUM (PARALLEL 0) t;
ANALYZE t(a,id);
SELECT 1 / ((count(*)={n} AND count(DISTINCT id)={n}
    AND count(*) FILTER(WHERE a=rpad('s0000001',{w},'x'))=310
    AND count(DISTINCT tenant_id)={k})::int) AS shape_ok FROM t \gset
"""
    return sql+p.v.fixture(q).split('AS prior_ok FROM pg_stats',1)[1].split(r'\gset',1)[1].lstrip('\r\n')
def keys(q,probe):
    return re.sub('s000000[1-8]','s0000001',p.keys(q,probe))
def render(q):
    load,probe,labels=d.render1(q,fixture(q))
    return load,keys(q,probe),labels
def cases():
    for tag,x in t.cases('jointleaf_rank',jobs,render):
        q=x['params']
        assert x['aux_query']==d.AUX
        d.shape(x)
        assert x['aux']['actual']==q['k']
        y=dict(x,labels=[r[:3]for r in x['labels'][::2]],parts=[dict(v=u['v'],plans=u['plans'][::2])for u in x['parts']])
        z=e.p.observe(y)
        for part in x['parts']:
            v=part['v']
            for (arm,k,i,m),doc in zip(x['labels'][1::2],part['plans'][1::2],strict=True):
                if v!='btmeter':assert doc['Plan']==[]
                elif arm=='i'and i>=0:
                    assert len(doc['Plan'])==len(d.COUNTERS)
                    z[v,k,arm][i].update(zip(d.COUNTERS,doc['Plan']))
        for k in range(1,9):
            assert len({tuple(u[i]for i in d.COUNTERS)for u in z['btmeter',k,'i']})==1
        for arm in e.p.ARM:
            assert len({(z[v,j,arm][0]['path'],z[v,j,arm][0]['cost'])for v in NAMES for j in range(1,9)})==1
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        def col(key):return [z['btmeter',j,'i'][0][key]for j in range(1,9)]
        def cost(v):return [int(median(u['us']for u in z[v,j,'i']))for j in range(1,9)]
        print(tag,z['base',1,'native'][0]['path'],col('search'),[f//x['params']['L']for f in col('forced2')],cost('base'),cost('btleafline'))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:report(list(cases()))
