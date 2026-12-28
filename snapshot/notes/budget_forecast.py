"""Threshold rule specified without using fresh responses.
Per-query features only. A never runs an unbounded sort in the model.
"""
from math import ceil
from fractions import Fraction
def forecast(x):
    phy={r['relname']:r for r in x['physical']}
    stats={r['attname']:r for r in x['stats']}
    b=x['params']['block']
    width=24+4+8+4+sum(stats[c]['avg_width']for c in ('a','b','c'))
    cap=(b*1024-24)//((int(width)+7)//8*8+4)
    d=stats['tenant_id']['n_distinct']
    old=phy['t']['reltuples']
    K=round(-old*d)if d<0 else round(d)
    ipages=phy['t_by_id']['bytes']//(1024*b)
    # Model two logical visits per primitive interval or leaf. Approximate
    # a one-row id probe, ignoring dead rows, caching and variable fanout.
    i=2*min(K+1,max(ipages-2,1))+1
    # Empty lookup measured on old examples only.
    a=4 if b==8 else 2
    def risk(n):
        low=a+ceil(n/cap)
        high=a+n
        return 1+max(Fraction(i,low),Fraction(high,i))
    # Avoid the largest t, where bitmap + sort was seen in prior fixtures.
    # This is an empirical restriction, not a planner threshold.
    t=min((2,8,32),key=risk)
    return dict(capacity=cap,k=K,i=i,empty=a,threshold=t,model_risk=float(risk(t)))
