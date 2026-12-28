"""Lower envelope of measured time plus an optional resource penalty."""
from fractions import Fraction as F
from statistics import median
import horizon_clock as h
def get():
    for tag,q,v,plans,rr in h.cases():
        for sparse,k in enumerate(('alpha','bravo')[::1-2*q['flip']]):
            for m in h.MODES:
                # The guest reported ns as integers before conversion to us.
                ns=median(round(u*1000)for u in rr[m,k])
                yield tag,v,sparse,m,plans[m,k][1],F(ns)/1000
def hull(table):
    for m,(b,t)in table.items():
        lo=F(0);hi=None
        for n,(x,y)in table.items():
            if b==x and t>y:hi=F(-1);break
            if b<x:lo=max(lo,(t-y)/(x-b))
            if b>x:hi=(y-t)/(b-x)if hi is None else min(hi,(y-t)/(b-x))
        if hi is None or lo<=hi:yield lo,m,hi
def measure(x,build,p):
    def numbers(m):
        a=[]
        for i in (0,1):
            values=[(b,u)for _,v,k,n,b,u in x if n==m and k==i and (not build or v==build)]
            assert len(values)==(6 if build else 18)
            a.append((F(values[0][0]),median(t for _,t in values)))
        return tuple((1-p)*l+p*r for l,r in zip(*a))
    return {m:numbers(m)for m in h.MODES}
if __name__=='__main__':
    xs=list(get())
    for build in (None,*h.NAMES):
        for p in (0,F(1,2),1):
            table=measure(xs,build,p)
            intervals=sorted(hull(table))
            assert intervals[0][0]==0 and intervals[-1][-1]is None
            assert all(i[-1]==j[0]for i,j in zip(intervals,intervals[1:]))
            print(build,p,[(m,round(float(a),6))for a,m,b in intervals])
