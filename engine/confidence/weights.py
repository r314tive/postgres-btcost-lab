"""Minimum change of case frequencies that erases the measured advantage."""
from fractions import Fraction as F
import csv,math,sys
from collections import defaultdict
from pathlib import Path
from bounds import W,SCALE,units
from phases import save
from evidence import require

def tie(values):
    """Integer savings for equally frequent cases. Return exact mass and a witness."""
    n=len(values)
    require(n>0 and all(isinstance(v,int) for v in values),'integer savings')
    equal=F(1,n)
    p=[equal]*n
    orient=1 if sum(values)>=0 else -1
    costs=[x*orient for x in values]
    goal=sum(costs)*equal
    if goal==0:return F(0),p
    low=min(costs)
    if low>0:return None,None
    target=costs.index(low)
    for i in sorted(range(n),key=lambda j:-costs[j]):
        spread=costs[i]-low
        if spread==0 or goal==0:break
        mass=min(p[i],goal/spread)
        goal-=mass*spread
        p[i]-=mass
        p[target]+=mass
    require(goal==0 and sum(p)==1 and min(p)>=0,(values,p))
    require(sum(v*w for v,w in zip(values,p))==0,(values,p))
    tv=sum(abs(q-equal) for q in p)/2
    require(tv==p[target]-equal,(values,tv,p))
    return tv,p

def read(path):
    with path.open() as f:return list(csv.DictReader(f))

def run(folder,stage='kperf'):
    d=Path(folder)
    perf=stage=='kperf'
    rows=read(d/(stage+'.csv'))
    groups=defaultdict(dict)
    for r in rows:
        mode=r['mode'] if perf else r['mode']+r['tx']
        k=r['case'],int(r['pct']),r['build']
        require(k not in groups[mode],k)
        paired=-round(float(r['paired_delta_us'])*SCALE)
        require(abs(paired/SCALE+float(r['paired_delta_us']))<1e-8,r)
        groups[mode][k]=units(r['tested_us']),paired
    effects=[]
    items=[]
    for mode,cells in sorted(groups.items()):
        names=sorted({z[0] for z in cells})
        builds=sorted({z[2] for z in cells})
        comparisons=[('native',b,'separate') for b in builds if b!='native']
        comparisons+=[('native',b,'paired') for b in builds if b not in ('native','kpool','kplus')]
        if perf:comparisons.extend([('kpool','kplus','separate'),('kpool','kplus','paired')])
        for q in W:
            def times(b):return [cells[c,q,b][0] for c in names]
            if perf:
                pg,choice,pool,both=[times(b) for b in ['native','kcache','kpool','kplus']]
                for c,a,b,e,f in zip(names,pg,choice,pool,both):
                    effects.append(dict(case=c,mode=mode,pct=q,
                        memory_only_us=(a-e)/SCALE,decision_only_us=(a-b)/SCALE,
                        decision_after_memory_us=(e-f)/SCALE,memory_after_decision_us=(b-f)/SCALE,
                        joint_us=(a-f)/SCALE,interaction_us=((e-f)-(a-b))/SCALE))
            for base,bld,method in comparisons:
                if method=='separate':delta=[x-y for x,y in zip(times(base),times(bld))]
                else:delta=[cells[c,q,bld][1] for c in names]
                tv,w=tie(delta)
                n=len(delta)
                one_out=[(sum(delta)-x)/((n-1)*SCALE) for x in delta]
                items.append(dict(mode=mode,pct=q,baseline=base if method=="separate" else bld+"_off",build=bld,method=method,
                    cases=' '.join(names),saving_us=sum(delta)/(n*SCALE),min_saving_us=min(delta)/SCALE,
                    max_saving_us=max(delta)/SCALE,one_out_low_us=min(one_out),one_out_high_us=max(one_out),
                    mass_pct=None if tv is None else float(tv*100),
                    tie_weights='' if w is None else ' '.join(map(str,w)),
                    worst=names[delta.index(min(delta))],best=names[delta.index(max(delta))]))
    save(d,stage+'-weights.csv',items)
    if perf:save(d,'kperf-effects.csv',effects)
    return items

if __name__=='__main__':run(*sys.argv[1:])
