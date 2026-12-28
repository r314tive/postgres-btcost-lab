"""Conditional minimax choice of one binary for the whole measured traffic mix."""
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path
import json
from bounds import W, SCALE, fixed, counts, units
from evidence import require
from allocperf import BUILDS, MODES
from weights import read
from phases import save
FEE={'native':0,'kpool':0,'kcache':1,'kplus':1}

def matrix(values,names,pct,grid=W):
    # For every ordered pair retain a witness of the largest additive time loss.
    n=len(names)
    d={}
    for b in BUILDS:
        for a in BUILDS:
            points=[[(w,values[c,w,b],values[c,w,a]) for w in grid] for c in names]
            score,x,y,p=fixed(points,n*pct,(1,1),True)
            require(score==x-y and len(p)==n and sum(p)==n*pct,(a,b,p))
            require(score==sum(values[c,w,b]-values[c,w,a] for c,w in zip(names,p)),p)
            d[b,a]=(F(score,SCALE*n),FEE[b]-FEE[a],p)
    return d,counts(points)[pct*n]

def choice(mat,cost):
    losses={}
    for b in BUILDS:
        losses[b]=max((x+s*cost,a) for (bid,a),(x,s,p) in mat.items() if bid==b)
    best=min(v for v,a in losses.values())
    require(best>=0,'self comparison')
    return tuple(b for b in BUILDS if losses[b][0]==best),losses

def bands(mat):
    # All lines are rational and their slopes are -1, 0 or 1.
    cuts={F(0)}
    for ((x,s,_),(y,t,_)) in combinations(mat.values(),2):
        if s!=t and (y-x)/(s-t)>0:cuts.add((y-x)/(s-t))
    points=sorted(cuts)
    out=[]
    for lo,hi in zip(points,points[1:]+[None]):
        best,_=choice(mat,(lo+hi)/2 if hi is not None else lo+1)
        contact,_=choice(mat,lo)
        # Exact ties at a single point are preserved.
        if out and best==out[-1][2]==contact:
            out[-1]=(out[-1][0],hi,best,out[-1][3])
        else:out.append((lo,hi,best,contact))
    return out

def run(d):
    d=Path(d)
    row=read(d/'kperf.csv')
    fee=F(json.loads((d/'training-cost.json').read_text(),parse_float=F)['total_s'])
    names=sorted({r['case'] for r in row})
    require(len(names)==12,'scenarios')
    table=[]
    proofs=[]
    sections=[]
    for mode in MODES:
        obs={(r['case'],int(r['pct']),r['build']):units(r['tested_us']) for r in row if r['mode']==mode}
        require(len(obs)==len(BUILDS)*len(names)*len(W),'inputs')
        for pct in W:
            mat,total=matrix(obs,names,pct)
            for (b,a),(x,s,p) in mat.items():
                proofs.append(dict(mode=mode,pct=pct,build=b,other=a,intercept=str(x),us=float(x),slope=s,
                        cases=' '.join(names),shares=' '.join(map(str,p))))
            for lo,hi,b,contact in bands(mat):
                sections.append(dict(mode=mode,pct=pct,penalty_from=str(lo),penalty_to='' if hi is None else str(hi),
                       calls_million_above=0 if hi is None else float(fee/hi),
                       calls_million_below='' if lo==0 else float(fee/lo),selected=' '.join(b),
                       ties_at_lower_penalty=' '.join(contact)))
            for million in (10,50,100,1000,0):
                cost=fee/million if million else F(0)
                best,loss=choice(mat,cost)
                const={b:sum(F(obs[c,pct,b],len(names)*SCALE) for c in names)+FEE[b]*cost for b in BUILDS}
                for b in BUILDS:
                    x,s,p=mat[b,'native']
                    worst,opp=loss[b]
                    grid=mat[b,opp][2]
                    def amount(a):return sum(F(obs[c,w,a],len(names)*SCALE) for c,w in zip(names,grid))+FEE[a]*cost
                    require(amount(b)-min(amount(a) for a in BUILDS)==worst,'bad witness')
                    require(const[b]-min(const.values())<=worst,'constant mix')
                    table.append(dict(mode=mode,pct=pct,assignments=total,million=million or 'sunk',fee_us=float(cost),
                        build=b,equal_us=float(const[b]),equal_best=int(const[b]==min(const.values())),
                        max_excess_pg_us=float(x+s*cost),regret_us=float(worst),opponent=opp,chosen=int(b in best),
                        cases=' '.join(names),worst_shares=' '.join(map(str,grid))))
    save(d,'deployment.csv',table)
    save(d,'deployment-pairs.csv',proofs)
    save(d,'deployment-bands.csv',sections)
    return table

if __name__=='__main__':
    import sys
    run(sys.argv[1])


def note(d):
    from costreport import TITLE
    from report import num
    data=read(Path(d)/'deployment.csv')
    changes=read(Path(d)/'deployment-bands.csv')
    lines=['### Which build would I keep for the whole run?\n']
    add=lines.append
    add('Choose one of four builds given a protocol, call count and overall share of key 7. Each of the 12 histories has equal weight and a local share of 0, 10, 50 or 100%. Charge kcache and kplus once for training and fitting. Exclude development, compiling and connection setup as in kperf.\n')
    add('For each assignment I compare with the fastest single build in hindsight. Regret is the extra µs per call. I minimize the largest regret over all assignments. The last column gives the volume at which this choice changes from kpool to kplus on the measured grid. It ignores timing noise.\n')
    add('| Mode | Key 7 | Assignments | At 100M | Worst regret | Worst difference vs PG | Switch to kplus, M |')
    add('|---|---:|---:|---|---:|---:|---:|')
    for r in data:
        if r['chosen']!='1' or r['million']!='100':continue
        periods=[p for p in changes if (p['mode'],p['pct'])==(r['mode'],r['pct'])]
        require([p['selected'] for p in periods] == (['kpool'] if r['pct']=='0' else ['kplus','kpool']),periods)
        cutoff=num(float(periods[0]['calls_million_above']),1) if r['pct']!='0' else 'none'
        add('| '+TITLE[r['mode']]+' | '+r['pct']+'% | '+r['assignments']+' | '+r['build']+' | '+num(float(r['regret_us']),3)+' | '+num(float(r['max_excess_pg_us']),3)+' | '+cutoff+' |')
    add('')
    add('A positive worst difference means the chosen build can lose to PostgreSQL. At 10% key 7 in autocommit with equal local shares, selection loses to kpool on average even with training paid. With just the overall share known, kplus reduces worst regret over very long runs. Minimizing regret allows regressions.\n')
    add('See deployment-pairs.csv, deployment.csv and deployment-bands.csv for differences, worst assignments and fee boundaries. [The method](decision.md) includes an enumeration check on small grids. The comparison fixes history costs, weights and the selected build throughout, without retraining.\n')
    return '\n'.join(lines)
