"""Empirical minimax solution for two indistinguishable states and seven prices.
Times are from three warm EXPLAINs on the base binary, without planning.
"""
from fractions import Fraction as F
from statistics import median
from itertools import combinations
if __package__:from . import density_eval as e
else:import density_eval as e
def solve(pair,block,k):
    ctrl=e.d.c.CTRL
    obs={}
    def sig(x):
        return (x['stats'],x['aux']['actual'],[r[:5]for r in x['aux']['leaves']],
                [{a:b for a,b in i.items()if a!='relfilenode'}for i in x['physical']])
    states=[(x,z)for t,x,z in pair if x['params']['stage']=='twin'and x['params']['block']==block]
    assert len(states)==2 and sig(states[0][0])==sig(states[1][0])
    for x,z in states:
        obs[x['params']['layout']]={a:int(median(u['us']for u in z['base',k,a]))for a in ctrl}
    assert all(z['base',k,a][0]['cost']==states[0][1]['base',k,a][0]['cost'] for x,z in states for a in ctrl)
    raw=[obs[s]for s in ('early','late')]
    regret={a:tuple(F(s[a],min(s.values()))for s in raw)for a in ctrl}
    fixed=min((max(r),a)for a,r in regret.items())
    # Lower-left boundary of the convex hull: vertices plus crossings
    # of each segment with the diagonal of equal expected regrets.
    best=(fixed[0],fixed[1],fixed[1],F(1))
    for a,b in combinations(ctrl,2):
        u,v=regret[a],regret[b]
        slope=(u[0]-u[1])-(v[0]-v[1])
        if slope==0:continue
        p=(v[1]-v[0])/slope
        if not 0<=p<=1:continue
        value=p*u[0]+(1-p)*v[0]
        assert value==p*u[1]+(1-p)*v[1]
        best=min(best,(value,a,b,p))
    return raw,fixed,best
if __name__=='__main__':
    pair=[x for x in e.cases()if x[1]['params']['stage']=='twin']
    for block in (8,32):
        for k in range(1,9):
            rows,fixed,mixed=solve(pair,block,k)
            print(block,k,fixed,mixed,rows if k==6 else '')
