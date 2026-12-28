"""Exact interval for break-even under a capped geometric episode length."""
from fractions import Fraction as F
if __package__:
    from . import resident_chain as v,resident_delay as d
else:import resident_chain as v,resident_delay as d
def score(coef,q):
    total=F()
    for c in reversed(coef):total=c+q*total
    return total
def estimate(s):
    xs=list(s.cases())
    periods=[list(s.series(xs,h))for h in range(1,9)]
    assert len(xs)==8 and all(len(r)==32 for r in periods)
    for a in s.ARMS[1:]:
        delta=[0]+[sum(z[a]-z['native']for t,k,z in obs)for obs in periods]
        if a=='delayed':
            # First execution is identical by design; suppress timing noise.
            delta[1]=0
        coef=[b-p for p,b in zip(delta,delta[1:])]
        assert all(z<0 for z in coef[1:]) and coef[0]>=0
        assert sum(coef)<0
        lo,hi=F(0),F(1)
        for _ in range(56):
            mid=(lo+hi)/2
            if score(coef,mid)>0:lo=mid
            else:hi=mid
        assert score(coef,lo)>=0>=score(coef,hi)
        print(s.__name__,a,coef,format(float((lo+hi)/2),'.8f'))
if __name__=='__main__':
    estimate(v);estimate(d)
