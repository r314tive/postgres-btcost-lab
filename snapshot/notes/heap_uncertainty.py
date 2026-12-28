"""Resample complete designs. Keep sizes, layouts, both arms and both block
sizes together. Quantiles describe sensitivity to the synthetic design mix."""
from statistics import median
from collections import defaultdict
import random
import heap_pair as p,heap_wire as w,heap_local as m,heap_plan as hp
def group(q):
    if q['stage']=='heap_twins':return ('twin',q['n'])
    return ('grid',q['sizes'][0]-hp.SIZES[0])
def summaries(xs,arms):
    return {t:{a:median((sum(z[a,i,0])+sum(z[a,i,1]))/2 for i in range(9))for a in arms}for t,x,z,*_ in xs}
def effect(xs,pairs,a,b,block=None):
    vals=defaultdict(list)
    for t,x,*_ in xs:
        q=x['params']
        if q['stage']=='witness'or (block and q['block']!=block):continue
        row=pairs[t]
        vals[group(q)].append((row[a],row[b]))
    assert len(vals)==11 and sum(map(len,vals.values()))==(14 if block else 28)
    rows=[(sum(u for u,v in vs),sum(v for u,v in vs))for vs in vals.values()]
    def save(rs):return 100*(1-sum(v for u,v in rs)/sum(u for u,v in rs))
    rng=random.Random(9417)
    samples=sorted(save(rng.choices(rows,k=11))for _ in range(20000))
    drop=[save(rows[:i]+rows[i+1:])for i in range(11)]
    print(a,b,block,*(round(u,2)for u in [save(rows),samples[499],samples[19499],min(drop),max(drop)]))
if __name__=='__main__':
    print('base other block saving pct2.5 pct97.5 drop_min drop_max')
    for lib,base,alts in [(p,'off',['prev','order','unit','fit','joint']),(m,'off',['unit','read','local','mix']),(w,'btstride',['btheap'])]:
        xs=list(lib.cases())
        pairs=w.u.table(xs,'force_custom_plan',names=w.NAMES) if lib==w else summaries(xs,lib.ARMS)
        for alt in alts:
            for block in (None,8,32) if alt in ('unit','local','btheap') else (None,):
                effect(xs,pairs,base,alt,block)
