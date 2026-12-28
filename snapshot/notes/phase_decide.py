"""Independent decision experiment. No counters in the four priced builds.
The exact layout and measured F, S, V are used only for the subsequent audit.
"""
from statistics import median
import random,sys
if __package__:from . import jointleaf_jump as j,jointleaf_edge as e,phase_price as price
else:import jointleaf_jump as j,jointleaf_edge as e,phase_price as price
d=j.d
t=j.t
r=j.r
p=r.p.e.p
BINS=['base','btphasejump','btphaseprice','btphaseboth','btphasegate']
NAMES=BINS+['btmeter']
def stream():
    for b,L,k,width in [(8,261,38,128),(8,261,69,156),(32,1051,23,176),(32,1051,44,124)]:
        for delta,size in [(0,370),(1,370),(1,180),(L,760)]:
            g=L+delta
            ranks=[0,1,g//8,g//3,L-3,L-2,L-1,L] if g>L else [0,1,g//9,g//4,g//2,g-3,g-2,g-1]
            assert len(set(ranks))==8
            tag=f'decide-b{b}-k{k}-g{g}-a{size}'
            q=dict(tag=tag,k=k,initial=4*k,n=g*k,width=width,block=b,layout='fan',
                   arms=p.ARM,sizes=[size]*8,hook=d.c.LIB,hook_build=d.c.BUILD,L=L,per=g,ranks=ranks,
                   offsets=[i*k-j for j,i in enumerate(ranks)])
            yield tag,r.p.v.params(q,'regular')
    for tag,q in e.stream():
        if q['h']in (88,47):yield tag,dict(q,offsets=[0]*8)
def jobs():
    for tag,q in stream():
        order=NAMES.copy();random.Random(tag+'order').shuffle(order)
        yield tag,dict(q,order=order,reps=3,meter=d.PLUGIN[str(q['block'])])
def fixture(q):
    if q['stage']=='edges':return e.fixture(q)
    size=q['sizes'][0]
    return r.fixture(q).replace('<=302)',f'<={size-8})').replace('=310','=310'if size==310 else f'={size}')
def keys(q,sql):
    if q['stage']=='edges':return sql
    out=r.keys(q,sql)
    assert q['k']>8 and all(str(r.p.ID+43*(1+rk*q['k'])) in out for rk in q['ranks'])
    return out
def render(q):
    setup,probe,labels=d.render1(q,fixture(q))
    return setup,keys(q,probe),labels
def cases():
    for tag,x in t.cases('phase_decide',jobs,render):
        q=x['params']
        assert x['aux_query']==d.AUX
        d.shape(x)
        y=dict(x,labels=[r[:3]for r in x['labels'][::2]],parts=[dict(v=u['v'],plans=u['plans'][::2])for u in x['parts']])
        z=p.observe(y)
        for part in x['parts']:
            v=part['v']
            for (arm,k,i,m),doc in zip(x['labels'][1::2],part['plans'][1::2],strict=True):
                if v!='btmeter':assert doc['Plan']==[]
                elif arm=='i'and i>=0:
                    assert len(doc['Plan'])==len(d.COUNTERS)
                    z[v,k,arm][i].update(zip(d.COUNTERS,doc['Plan']))
        for k in range(1,9):
            assert len({tuple(u[i]for i in d.COUNTERS)for u in z['btmeter',k,'i']})==1
            for arm in q['arms']:
                assert len({(z[v,k,arm][0]['path'],z[v,k,arm][0]['cost'])for v in ('base','btmeter','btphasejump')})==1
        yield tag,x,z
def series(xs):
    for tag,x,z in xs:
        q=x['params']
        pivots=[(a,b or None)for a,b,*_ in x['aux']['leaves'][1:]]
        for k,off in enumerate(q['offsets'],1):
            arg=r.p.ID+43*(k+off)
            model=price.predict(pivots,arg)
            a=z['btmeter',k,'i'][0]
            actual=(a['forced2']//q['L'],a['search'],a['pages'])
            costs=[z[v,k,'i'][0]['cost'] for v in BINS]
            native=[z[v,k,'native'][0]['path']for v in BINS]
            times=[[median(u['us']for u in z[v,k,arm])for v in BINS]for arm in ['native','i']]
            yield tag,k,model,actual,costs,native,times
def report(xs):
    for tag,x,z in xs:
        rr=list(series([(tag,x,z)]))
        print(tag,sum(y[2]==y[3]for y in rr),[''.join(y[5][i]for y in rr)for i in range(len(BINS))],rr[-1][4])
    for stage in ['regular','edges',None]:
        rows=list(series([s for s in xs if stage is None or s[1]['params']['stage']==stage]))
        print('stage',stage,len(rows),'exact',sum(y[2]==y[3]for y in rows),'native usec',[sum(y[6][0][i]for y in rows)for i in range(len(BINS))])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:report(list(cases()))
