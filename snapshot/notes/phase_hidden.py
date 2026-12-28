"""Counterexample to a root-only traversal estimator even with adjacent prefixes.
Move seven hidden groups between first and last, preserving leaf endpoints,
the values in every root separator and the total number of distinct tenants.
"""
from statistics import median
import random,sys
if __package__:from . import phase_decide as s
else:import phase_decide as s
d=s.d
t=s.t
NAMES=s.NAMES
def jobs():
    for b,L,m,w in [(8,261,53,132),(8,261,108,140),(32,1051,27,168),(32,1051,52,124)]:
        for loc in ('early','late'):
            tag=f'hidden-b{b}-m{m}-{loc}'
            order=NAMES.copy();random.Random(tag).shuffle(order)
            q=dict(tag=tag,k=19,initial=76,n=m*L,width=w,block=b,layout=loc,
                   arms=s.p.ARM,sizes=s.e.e.twin.SIZES,hook=d.c.LIB,hook_build=d.c.BUILD,L=L,h=0,m=m,offsets=[0]*8)
            yield tag,dict(s.r.p.v.params(q,'edges'),order=order,reps=3,meter=d.PLUGIN[str(b)])
def render(q):
    sql=s.e.fixture(q)
    m=q['m']
    old=f'count(DISTINCT tenant_id)={m+8})'
    assert sql.count(old)==1
    return d.render1(q,sql)
def cases():
    common={}
    for tag,x in t.cases('phase_hidden',jobs,render):
        q=x['params'];m=q['m'];L=q['L']
        data=x['aux']['leaves']
        assert d.shape(x)[:2]==(m-1,m-1)
        assert [row[0]for row in data[1:]]==list(range(9,8+m))
        assert x['aux']['actual']==m+8 and all(u[4]==L for u in data)
        sig=([row[:5]for row in data],x['stats'],[{k:a for k,a in v.items()if k!='relfilenode'}for v in x['physical']])
        assert sig==common.setdefault(q['n'],sig)
        y=dict(x,labels=[r[:3]for r in x['labels'][::2]],parts=[dict(v=u['v'],plans=u['plans'][::2])for u in x['parts']])
        z=s.p.observe(y)
        for part in x['parts']:
            v=part['v']
            for (arm,k,i,is_meter),doc in zip(x['labels'][1::2],part['plans'][1::2],strict=True):
                if v!='btmeter':assert doc['Plan']==[]
                elif arm=='i'and i>=0:
                    assert len(doc['Plan'])==len(d.COUNTERS)
                    z[v,k,arm][i].update(zip(d.COUNTERS,doc['Plan']))
        for k in range(1,9):
            assert len({tuple(u[i]for i in d.COUNTERS)for u in z['btmeter',k,'i']})==1
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        rr=list(s.series([(tag,x,z)]))
        q=x['params']
        print(tag,rr[4][2:5],''.join(r[5][2]for r in rr),[median(w['us']for w in z[v,5,'i'])for v in s.BINS[:2]],
              [median(w['us']for w in z['base',k,'a'])for k in range(4,8)])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:report(list(cases()))
