"""Prospective test of a boundary-rank hypothesis on 18 additional tables.
Fixed width two-column index, bulk-built pages of L unique data pairs.
There is exactly one result, in the first tenant, at zero-based rank r.
"""
import random,sys
if __package__:from . import jointleaf_rank as r
else:import jointleaf_rank as r
t=r.t
d=r.d
NAMES=['base','btmeter']
def jobs():
    for b,L,k,width in [(8,261,40,120),(32,1051,31,168)]:
        for delta in [3,7,9,13,16,31,42,L//2,L]:
            n=L+delta
            ranks=[0,1,L//4,L//2,L-2,L-1,L,L+1]
            tag=f'phase-b{b}-k{k}-d{delta}'
            order=NAMES.copy();random.Random(tag).shuffle(order)
            q=dict(tag=tag,k=k,initial=4*k,n=n*k,width=width,block=b,layout='fan',
                   arms=['i'],sizes=[310]*8,hook=d.c.LIB,hook_build=d.c.BUILD,L=L,per=n,ranks=ranks,
                   offsets=[i*k-j for j,i in enumerate(ranks)])
            yield tag,dict(r.p.v.params(q,'phase'),order=order,reps=3,meter=d.PLUGIN[str(b)])
def predict(q,rank):
    L=q['L'];delta=q['per']-L
    return L*min(q['k']-1,1+L//delta) if rank==L else 0
render=r.render
def cases():
    for tag,x in t.cases('jointleaf_phase',jobs,render):
        assert x['aux']['actual']==x['params']['k']
        assert all(row[4]==x['params']['L']for row in x['aux']['leaves'][:-1])
        z=d.observe(x)
        assert len({z['base','i',j][0]['cost']for j in range(1,9)})==1
        yield tag,x,z
def series(xs):
    for tag,x,z in xs:
        q=x['params']
        for k,rk in enumerate(q['ranks'],1):
            u=z['btmeter','i',k][0]
            yield tag,q['L'],rk,predict(q,rk),u['forced2'],u['search'],u['pages'],u['b']
def report(xs):
    rr=list(series(xs))
    print(len(rr),sum(p==f for _,_,_,p,f,*w in rr),'exact')
    for t,L,rk,p,f,s,h,b in rr:
        if rk==L or f!=p:print(t,rk,p//L,f//L,s,h,b)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:report(list(cases()))
