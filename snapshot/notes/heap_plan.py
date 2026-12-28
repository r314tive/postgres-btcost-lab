"""Frozen comparison: disjoint regular tables, exact twins, two previous witnesses."""
import sys,random
from statistics import median
if __package__:from . import stride_test as s,heap_twins as twins
else:import stride_test as s,heap_twins as twins
t=s.t
d=s.d
p=s.s.p
BINS=['base','btstride','btheap']
NAMES=BINS+['btmeter']
DESIGN=((7,12103,164),(37,21611,108),(57,27911,224),(83,34969,142),
        (115,39390,172),(91,53503,122),(-1,29600,184),(-2,43100,126))
SIZES=[12,51,116,173,269,488,1000,2500]
def stream():
    yield from twins.jobs()
    for tag,q in s.stream():
        if tag in ('short-b32-g3-k6017','short-b32-g90-k350'):
            yield tag,dict(q,stage='witness')
    for b,L in ((8,261),(32,1051)):
        for j,(g,n,w)in enumerate(DESIGN):
            G=g if g>0 else L+1 if g==-1 else L*2
            K=round(n/G)
            tag=f'fresh-b{b}-g{G}-k{K}'
            ranks=[(G-1)*((5*i+j)%8)//7 for i in range(8)]
            sizes=[v+j*(1+i*i) for i,v in enumerate(SIZES)]
            q=dict(tag=tag,k=19,initial=76,n=G*K,width=w,block=b,layout='fan',
                   arms=p.p.ARM,sizes=sizes,hook=d.c.LIB,hook_build=d.c.BUILD,
                   L=L,per=G,actual=K,ranks=ranks,offsets=[r*K for r in ranks])
            assert K>8 and sum(sizes)+2000<q['n']
            yield tag,p.v.params(q,'short'if g>0 else'long')
def jobs():
    for tag,q in stream():
        order=NAMES.copy();random.Random(tag+'heap').shuffle(order)
        yield tag,dict(q,order=order,reps=5,meter=d.PLUGIN[str(q['block'])])
def fixture(q):
    return twins.fixture(q) if q['stage']=='heap_twins'else s.s.fixture(q)
def render(q):
    setup,probe,labels=d.render1(q,fixture(q))
    return setup,p.keys(q,probe),labels
def recorded():
    # First 19 loads have the old leaf inventory. At 53508 rows b8
    # grew a second internal level. Suppress only the optional inventory.
    for tag,x in t.cases('heap_plan',jobs,render):
        assert x['aux_query'] in (d.AUX,p.e.AUX)
        if x['aux']['leaves']:d.shape(x)
        else:assert x['aux']['shape']=='0 0' and x['aux_query']==p.e.AUX
        y=dict(x,labels=[r[:3]for r in x['labels'][::2]],parts=[dict(v=u['v'],plans=u['plans'][::2])for u in x['parts']])
        z=p.p.observe(y)
        for part in x['parts']:
            v=part['v']
            for (arm,k,i,m),doc in zip(x['labels'][1::2],part['plans'][1::2],strict=True):
                if v!='btmeter':assert doc['Plan']==[]
                elif arm=='i'and i>=0:
                    assert len(doc['Plan'])==len(d.COUNTERS)
                    z[v,k,arm][i].update(zip(d.COUNTERS,doc['Plan']))
        yield tag,x,z
def cases():
    for tag,x,z in recorded():
        q=x['params']
        assert q['actual']==x['aux']['actual']
        for k in range(1,9):
            for arm in q['arms']:
                assert len({(z[v,k,arm][0]['cost'],z[v,k,arm][0]['path'])for v in ['base','btstride','btmeter']})==1
            if q['stage']=='heap_twins':
                for v in NAMES:assert z[v,k,'ba'][0]['exact']==q['heap_pages'][k-1]
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        q=x['params']
        print(tag,round(x['stats'][0]['correlation'],4),
              [''.join({'a':'A','ba':'B','i':'I'}.get(z[v,k,'native'][0]['path'],'?') for k in range(1,9))for v in BINS[1:]],
              [sum(median(u['us']for u in z[v,k,'native'])for k in range(1,9))for v in BINS],
              [(a,[z[v,3,a][0]['cost'] for v in BINS[1:]])for a in ('a','ba')])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,p.e.AUX)
    else:report(list(cases()))
