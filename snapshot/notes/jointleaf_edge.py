"""Move the only gap in the sequence of separator values to the edge of a run.
The first jump is after a *repeated* value. The final jump has no separator.
The intermediate separators differ by exactly one. Both escape the gate.
"""
import random,sys
from statistics import median
if __package__:from . import jointleaf_twins as twin
else:import jointleaf_twins as twin
p=twin.p
d=p.d
e=p.e
t=p.t
NAMES=p.NAMES+['btmeter']
DESIGN=[(8,261,33,32,144),(32,1051,31,28,196),(8,261,88,84,108),(32,1051,47,45,104)]
def stream():
    for b,L,h,m,w in DESIGN:
        for loc in ('early','late'):
            tag=f'edge-b{b}-h{h}-m{m}-{loc}'
            q=dict(tag=tag,k=19,initial=76,n=(h+m)*L,width=w,block=b,layout=loc,
                   arms=e.p.ARM,sizes=e.twin.SIZES,hook=d.c.LIB,hook_build=d.c.BUILD,L=L,h=h,m=m)
            yield tag,p.v.params(q,'edges')
def jobs():
    for tag,q in stream():
        order=NAMES.copy();random.Random(tag+'order').shuffle(order)
        yield tag,dict(q,order=order,reps=5,meter=d.PLUGIN[str(q['block'])])
def fixture(q):
    sql=e.twin.fixture(q)
    m=q['m']
    for src,rep in [('1+8*j+CASE','1+j+(CASE WHEN j=0 THEN 0 ELSE 7 END)+CASE'),
                    ('THEN 8 ELSE 0 END END',f'THEN (CASE WHEN j IN (0,{m-1}) THEN 8 ELSE 1 END) ELSE 0 END END')]:
        assert sql.count(src)==1
        sql=sql.replace(src,rep)
    return sql
def render(q):return d.render1(q,fixture(q))
def cases():
    common={}
    for tag,x in t.cases('jointleaf_edge',jobs,render):
        q=x['params'];aux=x['aux']
        assert x['aux_query']==d.AUX
        n,g,count,holes,mass=d.shape(x)
        assert n==q['h']+q['m']-1 and g==q['m'] and holes==0
        assert aux['actual']==q['m']+8
        sig=([r[:5]for r in aux['leaves']],x['stats'],[{k:a for k,a in r.items()if k!='relfilenode'}for r in x['physical']])
        assert all(r[4]==q['L']for r in aux['leaves'])and sig==common.setdefault(q['n'],sig)
        y=dict(x,aux_query=e.AUX,labels=[r[:3]for r in x['labels'][::2]],parts=[dict(v=u['v'],plans=u['plans'][::2])for u in x['parts']])
        z=p.verify(y)
        for part in x['parts']:
            v=part['v']
            for (arm,k,i,m),doc in zip(x['labels'][1::2],part['plans'][1::2],strict=True):
                if v!='btmeter':assert doc['Plan']==[]
                elif arm=='i'and i>=0:
                    assert len(doc['Plan'])==len(d.COUNTERS)
                    z[v,k,arm][i].update(zip(d.COUNTERS,doc['Plan']))
        for k in range(1,9):
            assert len({tuple(u[i]for i in d.COUNTERS)for u in z['btmeter',k,'i']})==1
            assert z['btjointgate',k,'i'][0]['cost']<z['base',k,'i'][0]['cost']
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        u=z['btmeter',6,'i'][0]
        print(tag,u['search'],u['forced2'],u['b'],[median(u['us']for u in z[v,6,'i'])for v in p.NAMES[:2]],
              [(''.join(z[v,k,'native'][0]['path']for k in range(1,9)),sum(median(u['pe']for u in z[v,k,'native'])for k in range(1,9)))for v in p.NAMES[1::2]])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:report(list(cases()))
