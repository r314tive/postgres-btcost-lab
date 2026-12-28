"""Move requested ids through a fixed logical B-tree. Change the location of
the dense page while preserving all split keys and number of distinct tenants.
No instrumentation in the two measured stock or optimized binaries.
"""
import random,re,sys
from statistics import median
from collections import Counter
if __package__:from . import jointleaf_plan as p
else:import jointleaf_plan as p
NAMES=['base','btleafline','btmeter']
d=p.d
e=p.e
t=p.t
def jobs():
    for tag,q in e.twin.jobs0():
        if q['layout']not in ('early','middle','late'):continue
        L,h,m=[q[k]for k in ('L','h','m')]
        for pivot,off in [('low',0),('head',(h//2)*L),('entry',h*L+L//2),('deep',(h+m//2)*L+L//2),('top',q['n']-8)]:
            j=tag+'-'+pivot
            order=NAMES.copy();random.Random(j+'m').shuffle(order)
            yield j,dict(q,tag=j,offsets=[off]*8,pivot=pivot,order=order,reps=5,meter=d.PLUGIN[str(q['block'])])
def fixture(q):
    sql=e.twin.fixture(q)
    off=q['offsets'][0];n=q['n']
    a=sql.index('CASE WHEN i<=8 THEN i')
    b=sql.index(' END AS akey',a)
    pos=f'(((i-1+{n-off})%{n})+1)'
    return sql[:a]+re.sub(r'\bi\b',pos,sql[a:b])+sql[b:]
def render(q):
    load,probe,labels=d.render1(q,fixture(q))
    return load,p.keys(q,probe),labels
def cases():
    same={};common={}
    for tag,x in t.cases('jointleaf_twins',jobs,render):
        assert x['aux_query']==d.AUX
        q=x['params'];d.shape(x)
        assert [r[:5]for r in x['aux']['leaves']]==same.setdefault(q['block'],[r[:5]for r in x['aux']['leaves']])
        assert all(r[4]==q['L']for r in x['aux']['leaves'])
        assert x['aux']['actual']==q['m']+8
        sig=(x['stats'],[{k:a for k,a in r.items()if k!='relfilenode'}for r in x['physical']])
        assert sig==common.setdefault((q['block'],q['pivot']),sig)
        y=dict(x,labels=[r[:3]for r in x['labels'][::2]],parts=[dict(v=u['v'],plans=u['plans'][::2])for u in x['parts']])
        z=e.p.observe(y)
        for part in x['parts']:
            v=part['v']
            for (arm,k,i,m),doc in zip(x['labels'][1::2],part['plans'][1::2],strict=True):
                assert m==1
                r=doc['Plan']
                if v!='btmeter':assert not r
                elif arm=='i'and i>=0:
                    assert len(r)==len(d.COUNTERS)and sum(r)>0
                    z[v,k,arm][i].update(zip(d.COUNTERS,r))
        for k in range(1,9):
            assert len({tuple(u[i]for i in d.COUNTERS)for u in z['btmeter',k,'i']})==1
            for arm in e.p.ARM:
                assert len({(z[v,k,arm][0]['path'],z[v,k,arm][0]['cost'])for v in NAMES})==1
        yield tag,x,z
def series(xs,k=6):
    for tag,x,z in xs:
        u=z['btmeter',k,'i'][0]
        def score(v,a):
            return median(u['us']for u in z[v,k,a])
        def win(v):
            return min((score(v,a),a)for a in e.p.c.CTRL)
        yield tag,u['search'],u['forced2'],u['check'],u['b'],[score(v,'i')for v in NAMES[:2]],[win(v)for v in NAMES[:2]]
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:
        for r in series(list(cases())):print(*r)
