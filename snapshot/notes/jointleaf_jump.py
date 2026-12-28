"""Independent test of the phase change within one index and the combined AM.
Rank zero means the first matching id within tenant 1. K and the data width are new.
"""
import random,sys
from statistics import median
from collections import defaultdict
if __package__:from . import jointleaf_rank as r
else:import jointleaf_rank as r
d=r.d
t=r.t
MEASURE=['base','btleafline','btleafhint','btleafdual']
NAMES=MEASURE+['btmeter']
def stream():
    for b,L,k,width in [(8,261,53,152),(32,1051,34,132)]:
        for delta in (-1,0,1,2,11):
            size=L+delta
            ranks=[0,1,size//8,size//2,*(range(min(L-2,size-4),min(L-2,size-4)+3)),size-1]
            assert len(set(ranks))==8
            tag=f'jump-b{b}-k{k}-rows{size}'
            q=dict(tag=tag,k=k,initial=4*k,n=size*k,width=width,block=b,layout='fan',
                   arms=['native','a','i','bi'],sizes=[310]*8,hook=d.c.LIB,hook_build=d.c.BUILD,L=L,per=size,ranks=ranks,
                   offsets=[i*k-j for j,i in enumerate(ranks)])
            yield tag,r.p.v.params(q,'jump')
def jobs():
    for tag,q in stream():
        order=NAMES.copy();random.Random(tag+'order').shuffle(order)
        yield tag,dict(q,order=order,reps=9,meter=d.PLUGIN[str(q['block'])])
render=r.render
def cases():
    for tag,x in t.cases('jointleaf_jump',jobs,render):
        q=x['params'];d.shape(x)
        assert x['aux']['actual']==q['k'] and x['aux_query']==d.AUX
        z=defaultdict(list)
        for part in x['parts']:
            v=part['v']
            for (arm,k,i,m),doc in zip(x['labels'],part['plans'],strict=True):
                if not m:u=d.s.h.s.measure(doc,arm,1)
                else:
                    if v!='btmeter':assert doc['Plan']==[]
                    elif arm=='i':
                        assert len(doc['Plan'])==len(d.COUNTERS)
                        u.update(zip(d.COUNTERS,doc['Plan']))
                    if i>=0:z[v,k,arm].append(u)
        for a in q['arms']:
            assert len({(z[v,j,a][0]['path'],z[v,j,a][0]['cost'])for v in NAMES for j in range(1,9)})==1
            for v in NAMES:
                for k in range(1,9):
                    rr=z[v,k,a]
                    assert len(rr)==9 and len({(u['path'],u['cost'],u['n'],u['b'],u['search'])for u in rr})==1
        for k in range(1,9):
            assert len({tuple(u[i]for i in d.COUNTERS)for u in z['btmeter',k,'i']})==1
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        def col(key):return [z['btmeter',j,'i'][0][key]for j in range(1,9)]
        def cost(k):return [median(u['us']for u in z[v,k,'i'])for v in MEASURE]
        print(tag,col('search'),[f//x['params']['L']for f in col('forced2')],cost(7),cost(8))
    for v in MEASURE:
        price=lambda z,v,j:median(u['us']for u in z[v,j,'i'])
        print(v,sum(price(z,v,j)for t,x,z in xs for j in range(1,9)),max((round(price(z,v,j)/price(z,'base',j),2),t,j)for t,x,z in xs for j in range(1,9)))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:report(list(cases()))
