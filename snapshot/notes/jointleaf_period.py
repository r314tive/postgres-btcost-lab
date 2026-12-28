"""Follow-up to delta=9 residuals. Exactly one potential internal alignment."""
import sys,random
if __package__:from . import jointleaf_phase as a
else:import jointleaf_phase as a
t=a.t
d=a.d
render=a.render
NAMES=a.NAMES
def jobs():
    L=261
    for step in (3,9,29,87):
        p=L//step
        for k in dict.fromkeys((p,p+1,p+max(2,p//2),2*p-1)):
            n=L+step
            ranks=[0,1,L//4,L//2,L-2,L-1,L,L+1]
            tag=f'align-b8-k{k}-d{step}'
            order=NAMES.copy();random.Random(tag).shuffle(order)
            q=dict(tag=tag,k=k,initial=4*k,n=n*k,width=140,block=8,layout='fan',
                   arms=['i'],sizes=[310]*8,hook=d.c.LIB,hook_build=d.c.BUILD,L=L,per=n,ranks=ranks,
                   offsets=[i*k-j for j,i in enumerate(ranks)])
            yield tag,dict(a.r.p.v.params(q,'align'),order=order,reps=3,meter=d.PLUGIN['8'])
def predict(q,r):
    L=q['L'];step=q['per']-L
    if r in (0,1,L,L+1):return a.predict(q,r)
    aligned=(L//step)+1
    available=max(0,(q['n']-1)//L-aligned)
    return L*min(available,1+(L-r)//step)
def cases():
    for tag,x in t.cases('jointleaf_period',jobs,render):
        assert x['aux']['actual']==x['params']['k']
        assert all(row[4]==261 for row in x['aux']['leaves'][:-1])
        yield tag,x,d.observe(x)
def series(xs):
    for tag,x,z in xs:
        q=x['params']
        for k,rk in enumerate(q['ranks'],1):
            u=z['btmeter','i',k][0]
            yield tag,rk,a.predict(q,rk),predict(q,rk),u['forced2']
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:
        rr=list(series(list(cases())))
        print(len(rr),sum(o==f for _,_,o,n,f in rr),sum(n==f for _,_,o,n,f in rr))
        for t,r,o,n,f in rr:
            if n!=f:print(t,r,n//261,f//261)
