"""All 2^6 choices of wide vs thin independently inside six B-tree regions.
Look at the same two forced scans, never use client time from the counter patch.
"""
import random,sys
from statistics import median
from functools import lru_cache
from collections import defaultdict
if __package__:from . import first_plan as f
else:import first_plan as f
t=f.t
d=f.d
NAMES=['base','btmeter','btphasejump']
L=1051
M=6
def jobs():
    masks=list(range(1<<M));random.Random('six').shuffle(masks)
    for mask in masks:
        tag=f'cube-{mask:02d}'
        q=dict(tag=tag,k=19,initial=76,n=L+M*(3*L+4),width=140,block=32,layout='wide',
               arms=['a','i'],sizes=[25,66,119,164,221,295,443,817],hook=d.c.LIB,
               hook_build=d.c.BUILD,L=L,m=M,mask=mask,offsets=[0]*8)
        order=NAMES.copy();random.Random(tag).shuffle(order)
        yield tag,dict(f.s.r.p.v.params(q,'cube'),order=order,reps=5,meter=d.PLUGIN['32'])
def render(q):
    sql=f.sparse.fixture(q)
    label=f'WHEN (w/2)/{L}=0 THEN'
    assert sql.count(label)==1
    sql=sql.replace(label,f"WHEN (w/2)/{L}=1-(({q['mask']} >> ((t0-2)/3)) & 1) THEN")
    return d.render1(q,sql)
def cases():
    common={}
    for tag,x,z in f.h.cases('first_cube',jobs,render,f.AUX):
        mask=x['params']['mask'];aux=x['aux'];data=aux['leaves']
        sig=([row[:4] for row in data],aux['firstleaf'],aux['visible'],aux['frequencies'],x['stats'],[{k:a for k,a in v.items()if k!='relfilenode'}for v in x['physical']])
        assert sig==common.setdefault('all',sig),tag
        sizes=[L]
        for j in range(M):
            sizes+=([L,2,2,L,L] if mask&(1<<j)else [2,L,L,2,L])
        assert [row[4]for row in data]==sizes
        expected=M*2+(L-2)*bin(mask).count('1')
        for k in range(1,9):
            b=z['btmeter',k,'i'][0]
            assert (b['forced2'],b['search'],b['pages'],b['b'])==(expected,2*M+1,4*M+1,6*M+3)
        yield tag,x,z
def worst_case(xs,v,k):
    """Empirical two-route minimax with k-th SQL parameter fixed. No probe costs.
    Optimizing over this same set gives a lower bound, not a held-out policy.
    """
    ratios={}
    for tag,x,z in xs:
        times=[median(w['us']for w in z[v,k,arm])for arm in ('a','i')]
        ratios[x['params']['mask']]=[t/min(times)for t in times]
    @lru_cache(None)
    def solve(selected,ones,budget):
        keep=[i for i in ratios if (i & selected)==ones]
        vals=[max(ratios[i][j]for i in keep)for j in (0,1)]
        if budget:
            for j in range(M):
                bit=1<<j
                if not selected&bit:
                    vals.append(max(solve(selected|bit,ones,budget-1),solve(selected|bit,ones|bit,budget-1)))
        return min(vals)
    return [solve(0,0,b)for b in range(M+1)]
def report(xs):
    groups=defaultdict(list)
    for tag,x,z in xs:groups[bin(x['params']['mask']).count('1')].append(z)
    for count,rows in sorted(groups.items()):
        print(count,len(rows),2*M+(L-2)*count,[median(u['us']for z in rows for k in range(1,9)for u in z[v,k,'i'])for v in ('base','btphasejump')])
    for v in ('base','btphasejump'):
        vals=[worst_case(xs,v,k)for k in range(1,9)]
        print(v,'largest regret ratio over 8 SQL parameters for 0..6 reads',*[round(max(col),4)for col in zip(*vals)])
        for k,col in enumerate(vals,1):print(k,*[round(x,3)for x in col])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,f.AUX)
    else:report(list(cases()))
