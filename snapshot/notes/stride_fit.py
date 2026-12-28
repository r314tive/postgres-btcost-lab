"""Exact discrete optimization in the one-scalar, two-action surrogate."""
from statistics import median
from math import sqrt
if __package__:from . import stride_train as s
else:import stride_train as s
def rows(xs,b,fuzzy=False):
    for tag,x,z in xs:
        q=x['params']
        if q['block']!=b or q['L']<2*q['per']:continue
        for k in range(1,9):
            def time(a):return median(u['us']for u in z['btstride',k,a])
            def cost(a):return z['btstride',k,a][0]['cost']
            a=min(('a','ba'),key=cost)
            if fuzzy and cost('a') <= 1.01*cost('ba'):a='a'
            yield (tag,k,a,(cost(a)-4.0125)/q['n'],time(a),time('i'),min(time('a'),time('ba'),time('i')))
def optimize(R):
    # At a tie allocate the non-I path. The surrogate neglects path pruning
    # and fuzzy comparisons. Test the final code with the real optimizer.
    points=sorted(set(r[3]for r in R))
    def score(p):
        return sum(i if p<cut else a for t,k,c,cut,a,i,m in R)
    loss,lo,hi=min((score(lo),lo,hi)for lo,hi in zip([0]+points,points+[1]))
    assert 0<lo<hi<1
    return lo,hi,sqrt(lo*hi),loss,sum(min(a,i)for t,k,c,cut,a,i,m in R),sum(r[-1]for r in R)
def fit(xs,b,fuzzy=False):
    r=list(rows(xs,b,fuzzy))
    a=optimize(r)
    print(b,len(r),'plateau, geometric center, totals',a)
    out=[optimize([v for v in r if v[0]!=t])[2]for t in sorted(set(v[0]for v in r))]
    print('LOTO',min(out),max(out))
    return a
if __name__=='__main__':
    xs=list(s.cases())
    for b in (8,32):
        for flag in (False,True):fit(xs,b,flag)
