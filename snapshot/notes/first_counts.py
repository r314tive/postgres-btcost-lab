"""Independent CPU counters for the long-run optimization and controls."""
import random,sys
if __package__:from . import first_plan as f,first_cube as c,first_extra as e
else:import first_plan as f,first_cube as c,first_extra as e
d=f.d
t=f.t
NAMES=['base','btmeter','btfirstmeter']
def stream():
    yield from f.sparse.stream()
    for tag,q in e.stream():
        if q['stage']=='single':yield tag,q
    for tag,q in c.jobs():
        if q['mask']in (1,3,7,15,31,42):yield tag,q
def jobs():
    for tag,q in stream():
        order=NAMES.copy();random.Random(tag+'lines').shuffle(order)
        yield tag,dict(q,order=order,reps=2,arms=['i'],meter=d.PLUGIN[str(q['block'])])
def render(q):
    if q['stage']=='cube':return c.render(q)
    if q['stage']=='single':return e.render(q)
    return f.render(q)
def predict(q):
    L=q['L'];m=q['m']
    s=bin(q['mask']).count('1')if q['stage']=='cube'else m*int(q['layout']=='wide')
    thin=0 if q['stage']=='single'else 2*(m-s)
    # First comparison, then probes at distances 32,64,... clipped to L.
    endpoints=1
    while (32 << (endpoints-1))<L:endpoints+=1
    return L*s+thin,s+thin,s*endpoints
def cases():
    for tag,x in t.cases('first_counts',jobs,render):
        q=x['params']
        assert x['aux_query']==f.AUX
        d.shape(x)
        rows={}
        for part in x['parts']:
            v=part['v']
            for (arm,k,i,m),doc in zip(x['labels'],part['plans'],strict=True):
                if i<0:continue
                if not m:
                    u=d.s.h.s.measure(doc,arm,1)
                    assert u['path']=='i' and u['n']==1
                else:
                    a=doc['Plan']
                    if v=='base':assert not a
                    else:assert len(a)==18
                    rows[v,k,i]=(u,a)
        expect=predict(q)
        for k in range(1,9):
            for i in range(q['reps']):
                paths=[rows[v,k,i][0]for v in NAMES]
                assert len({(u['path'],u['cost'],u['b'],u['search'])for u in paths})==1
                plain=rows['btmeter',k,i][1]
                fast=rows['btfirstmeter',k,i][1]
                assert (plain[0],plain[5])==(fast[0],fast[5])
                assert fast[16:]==[0,0]
                measured=(plain[17],fast[3],fast[4])
                assert measured==expect,(tag,k,measured,expect)
        yield tag,x,rows,expect
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,f.AUX)
    else:
        for t,x,rows,counts in cases():print(t,counts)
