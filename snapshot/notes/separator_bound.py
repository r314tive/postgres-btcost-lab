"""Conditional minimax for identical price inputs, different index packing.
Randomization allowed per query, independent of which packing it sees.
"""
from itertools import combinations
from collections import defaultdict
from statistics import median
import separator_fill as h
def solve(row):
    # Lower envelope of the maximum of two affine costs on each edge.
    # An optimum of the LP can use at most two nonzero plan probabilities.
    keys=list(row[0]);y=[{k:v/min(r.values())for k,v in r.items()} for r in row]
    det=min((max(w[k]for w in y),k)for k in keys)
    best=(det[0],det[1],det[1],1.)
    for a,b in combinations(keys,2):
        denom=y[0][a]-y[1][a]-y[0][b]+y[1][b]
        if denom==0:continue
        p=(y[1][b]-y[0][b])/denom
        if not 0<=p<=1:continue
        best=min(best,(max(p*w[a]+(1-p)*w[b]for w in y),a,b,p))
    return det,best
def pairs(xs):
    groups=defaultdict(list)
    for row in xs:groups[row[1]['params']['group']].append(row)
    for group,rr in groups.items():
        assert len(rr)==2
        a,b=sorted(rr,key=lambda r:r[1]['params']['ff']!=90)
        x,y=a[1],b[1]
        assert x['stats']==y['stats']
        for field in ('groups','actual','same','tenant'):
            assert x['aux'][field]==y['aux'][field]
        def phys(r):return [{k:v for k,v in s.items() if k!='relfilenode'}for s in r['physical']]
        if phys(x)!=phys(y):
            # One pair also differs in heap visibility. Keep all measurements
            # in the performance report, exclude it from the minimax claim.
            assert group=='pack-b8-k26-g232'
            px,py=phys(x),phys(y)
            assert {px[0].pop('relallvisible'),py[0].pop('relallvisible')}=={0,318}
            assert px==py
            continue
        for k in range(1,9):
            for v in ['base','btstride','btsepplain','btsepunit','btsepjump']:
                for arm in x['params']['arms']+['generic']:
                    left,right=[r[-1][v,arm,k][0]for r in (a,b)]
                    assert (left['path'],left['cost'])==(right['path'],right['cost'])
            yield group,k,a,b
def table(a,b,k,v,mode='us',j=None):
    rows=[]
    for r in [a,b]:
        w={}
        for arm in r[1]['params']['arms'][1:]:
            obs=r[-1][v,arm,k]
            if j is not None:obs=obs[j*3:j*3+3]
            w[arm]=median(u['us']+(u['prep']if mode=='total'else 0)for u in obs)
        rows.append(w)
    return rows
def results(xs,v,mode='us'):
    vals=[]
    for group,k,a,b in pairs(xs):
        prices=table(a,b,k,v,mode)
        det,mix=solve(prices)
        vals.append((det,mix,group,k,prices,[solve(table(a,b,k,v,mode,j))for j in (0,1)]))
    return vals
if __name__=='__main__':
    xs=list(h.cases())
    for v in ('base','btstride'):
        for mode in ('us','total'):
            vals=results(xs,v,mode)
            print(v,mode,sum(d[0]>1 for d,*_ in vals),len(vals))
            print('max deterministic',max(vals))
            print('max random',max(vals,key=lambda u:u[1][0]))
