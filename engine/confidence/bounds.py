"""Extrema of measured time ratios for unequal within-history key frequencies.

Each history has fixed traffic. Only the local fraction of hits to key 7 varies.
Use integer times on the recording grid for comparisons, with finite fractional
optimization and a fixed-sum dynamic program. No interpolation or fitted model.
"""
from pathlib import Path
import math,csv,sys
from collections import defaultdict
from evidence import require
from phases import save

SCALE=800000 # wire and perf print 5 decimal digits, 4 block means, midpoint of 2 rounds.
W=(0,10,50,100)
def units(x):
    v=round(float(x)*SCALE)
    require(v>0 and abs(v/SCALE-float(x))<1e-8,('off time grid',x))
    return v

def fixed(points,total,ratio,high):
    # Optimize num * ref - den * test for a fixed rational num / den.
    num,den=ratio
    table={0:(0,0,0,())}
    for i,options in enumerate(points):
        nxt={}
        for prev,(value,a,b,selection) in table.items():
            for w,x,y in options:
                s=prev+w
                if s>total or s+100*(len(points)-i-1)<total:continue
                score=value+num*x-den*y
                if s not in nxt or (score>nxt[s][0] if high else score<nxt[s][0]):
                    nxt[s]=(score,a+x,b+y,selection+(w,))
        table=nxt
    require(total in table,('sum not reachable',total))
    return table[total]

def extreme(points,total,high):
    # At zero the chosen ratio is attained, and there is no better ratio.
    ratio=(1,1)
    visited=set()
    while ratio not in visited:
        visited.add(ratio)
        value,a,b,p=fixed(points,total,ratio,high)
        if value==0:
            return dict(ref=a,test=b,p=p,gain=100*(a-b)/a,iterations=len(visited))
        ratio=b,a
    raise ValueError('ratio iteration failed')

def counts(points):
    z={0:1}
    for row in points:
        r=defaultdict(int)
        for t,n in z.items():
            for w,x,y in row:r[t+w]+=n
        z=r
    return z

def run(out,stage):
    out=Path(out)
    with (out/(stage+'.csv')).open() as f:raw=list(csv.DictReader(f))
    groups=defaultdict(dict)
    for r in raw:
        k=r['mode'] if stage=='kperf' else r['mode']+r['tx']
        idx=r['case'],int(r['pct']),r['build']
        require(idx not in groups[k],idx)
        groups[k][idx]=units(r['tested_us'])
    records=[]
    for mode,cells in sorted(groups.items()):
        names=sorted({z[0] for z in cells})
        require(sorted({z[1] for z in cells})==list(W),stage)
        builds=sorted({z[2] for z in cells})
        compare=[('native',b) for b in builds if b!='native']
        if stage=='kperf':compare+=[('kpool','kplus')]
        for base,bld in compare:
            points=[[(w,cells[c,w,base],cells[c,w,bld]) for w in W] for c in names]
            ways=counts(points)
            require(sum(ways.values())==len(W)**len(names),stage)
            for share in W:
                target=share*len(names)
                a=sum(cells[c,share,base] for c in names)
                b=sum(cells[c,share,bld] for c in names)
                rec=dict(mode=mode,baseline=base,build=bld,pct=share,cases=' '.join(names),
                         combinations=ways[target],all_distributions=sum(ways.values()),
                         equal_gain=100*(a-b)/a,equal_us=(a-b)/(len(names)*SCALE))
                for label in ('worst','best'):
                    v=extreme(points,target,label=='best')
                    require(sum(v['p'])==target,stage)
                    for key,build in [('ref',base),('test',bld)]:
                        require(sum(cells[c,w,build] for c,w in zip(names,v['p']))==v[key],stage)
                    rec[label+'_gain']=v['gain']
                    rec[label+'_pct']=' '.join(map(str,v['p']))
                    rec[label+'_us']=(v['ref']-v['test'])/(SCALE*len(names))
                    rec[label+'_ref']=v['ref']
                    rec[label+'_test']=v['test']
                require(rec['worst_gain']<=rec['equal_gain']+1e-10<=rec['best_gain']+2e-10,stage)
                records.append(rec)
    save(out,stage+'-bounds.csv',records)
    return records
if __name__=='__main__':run(*sys.argv[1:])
