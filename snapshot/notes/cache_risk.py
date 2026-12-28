"""Vary hot-parameter prevalence independently of the distribution in the relation."""
import sys,types
from collections import Counter,defaultdict
from fractions import Fraction
if __package__:
    from . import cache_row as row
else:
    import cache_row as row
c,t=row.c,row.t
NAMES=['base','mixfast','rowprice','riskpage']
STARTS=('cold','lead1','last1','lead5','last5','mixed','lead20','last20','hot')
def schedule(label):
    cold='RA'*13
    out=dict(cold=cold[:25],lead1='P'+cold[:24],last1=cold[:24]+'P',
             lead5='P'*5+cold[:20],last5=cold[:20]+'P'*5,mixed='PRPA'*6+'P',
             lead20='P'*20+cold[:5],last20=cold[:5]+'P'*20,hot='P'*25)[label]
    assert len(out)==25
    return out
# Use identical statement, labels and counter protocol, without changing cachetrial.
def bind(fn):
    return types.FunctionType(fn.__code__,dict(vars(c),schedule=schedule,STARTS=STARTS),fn.__name__)
measure=bind(c.observations)
def jobs():
    for tag,p in row.jobs():
        j=int(tag[1:3])
        if j<=12 and tag[:3] not in c.FIXTURES:continue
        i=j%4
        yield tag,dict(p,order=NAMES[i:]+NAMES[:i])
def render(p):return bind(c.render)(dict(p,tag=p['rotation']))
def cases():
    for tag,x in t.cases('cache_risk',jobs,render):
        groups=defaultdict(list)
        for rec in measure(x):groups[rec['v'],rec['mode'],rec['start']].append(rec)
        for v in NAMES:
            for start in STARTS:
                cust,gen=groups[v,c.MODES[1],start],groups[v,c.MODES[2],start]
                auto=groups[v,c.MODES[0],start]
                assert len(cust)==len(gen)==len(auto)==25
                assert [(r['cost'],r['path'],r['b']) for r in cust]==[(r['cost'],r['path'],r['b']) for r in groups['base',c.MODES[1],start]]
                for (pred,margin),actual in zip(row.rule.replay(cust,gen),auto):
                    assert (pred['chosen'],pred['b'])==(actual['chosen'],actual['b']),(tag,v,start,pred,actual,margin)
        yield tag,x,groups
def audit():
    xs=list(cases())
    for arm in c.MODES:
        for v in NAMES:
            ops=[]
            for tag,x,g in xs:
                for start in STARTS:
                    ys=g[v,arm,start]
                    b=sum(r['b'] for r in ys)
                    old=sum(r['b'] for r in g['base',arm,start])
                    ops.append((b,old,tag[:3],start,ys[-1]['generic']))
            print(arm,v,sum(o[0] for o in ops),sum(o[-1] for o in ops),
                  'better/equal/worse',[sum((b>old)-(b<old)==i for b,old,*_ in ops) for i in (-1,0,1)],
                  'max vs base',max((Fraction(b,old),tag,start,b,old) for b,old,tag,start,n in ops))
    for label in STARTS:
        print(label,*(sum(r['b'] for tag,x,g in xs for r in g[v,'auto',label]) for v in NAMES),
              'custom',sum(r['b'] for tag,x,g in xs for r in g['base',c.MODES[1],label]))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
