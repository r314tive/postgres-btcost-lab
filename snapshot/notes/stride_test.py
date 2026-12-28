"""Independent short runs and heap permutations, plus two calibration anchors."""
import sys,random
from statistics import median
if __package__:from . import stride_plan as s,stride_mixed as mixed
else:import stride_plan as s,stride_mixed as mixed
t=s.t
d=s.d
BINS=['base','btphaseboth','btstride','btstrideprice','btstrideblend']
NAMES=BINS+['btmeter']
DESIGN=[(3,18050,176),(13,29600,114),(25,39000,208),(42,24600,152),(62,46000,188),(90,31500,128)]
SIZES=[17,60,131,197,362,611,1037,2168]
def stream():
    for tag,q in s.stream():
        if q['per']==48:yield tag,dict(q,stage='anchor')
        if q['per']!=1:continue
        L,b=q['L'],q['block']
        for j,(G,n,w) in enumerate(DESIGN):
            K=round(n/G)
            tag=f'short-b{b}-g{G}-k{K}'
            ranks=[(G-1)*((i+j)%8)//7 for i in range(8)]
            yield tag,dict(q,tag=tag,stage='short',per=G,actual=K,n=G*K,width=w,ranks=ranks,
                           sizes=SIZES,offsets=[r*K for r in ranks])
    for tag,q in mixed.jobs():
        yield tag,q
        swap='cluster'if q['layout']=='mix'else'mix'
        name=tag.rsplit('-',1)[0]+'-'+swap
        # Identical logical population, including tenant numbers and chosen ids.
        yield name,dict(q,tag=name,layout=swap)
def jobs():
    for tag,q in stream():
        order=NAMES.copy();random.Random(tag+'cost-audit').shuffle(order)
        yield tag,dict(q,order=order,reps=3,meter=d.PLUGIN[str(q['block'])])
def fixture(q):
    return mixed.fixture(q) if q['stage']=='stride_mixed' else s.fixture(q)
def render(q):
    setup,probe,labels=d.render1(q,fixture(q))
    return setup,s.p.keys(q,probe),labels
def cases():
    common={}
    for tag,x,z in s.f.h.cases('stride_test',jobs,render,d.AUX):
        q=x['params']
        assert q['actual']==x['aux']['actual']
        if q['stage']=='stride_mixed':
            data=x['aux']['leaves'],q['groups'],q['starts'],q['steps'],q['offsets']
            assert data==common.setdefault(tag.rsplit('-',1)[0],data)
        for k in range(1,9):
            for arm in q['arms']:
                assert len({(z[v,k,arm][0]['cost'],z[v,k,arm][0]['path'])for v in ['base','btstride','btmeter']})==1
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        leaf=x['aux']['leaves'][1:]
        gaps=sum(b[0]-a[0]>1 for a,b in zip(leaf,leaf[1:]))
        print(tag,gaps,len(leaf)-1,round(x['stats'][0]['correlation'],3),
              [z[v,1,'i'][0]['cost'] for v in BINS],
              [''.join({'a':'A','ba':'B','i':'I'}.get(z[v,k,'native'][0]['path'],'?') for k in range(1,9))for v in BINS],
              [sum(median(u['us']for u in z[v,k,'native'])for k in range(1,9))for v in BINS])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:report(list(cases()))
