"""Cluster-level uncertainty and risk summaries. Keep cases and request mix fixed."""
import random,csv,statistics as st
from replay_math import ordered_sum
from evidence import require
def med(values):
    seq=sorted(values)
    i=len(seq)//2
    return seq[i] if len(seq)%2 else (seq[i-1]+seq[i])/2
def rollup(out,stage,values,builds,draws=1500):
    if 'native' not in builds or len(values)<64:return
    rows=[]
    rng=random.Random(14133)
    names=sorted({c for c,b,m,tx,p in values})
    for mode in ('auto','generic'):
        for tx in (0,1):
            for pct in (0,10,50,100):
                refs=[values[c,'native',mode,tx,pct] for c in names]
                for b in builds:
                    obs=[values[c,b,mode,tx,pct] for c in names]
                    blocks=[[(r[0],r[1],r[2],v[1]) for r,v in zip(x,y)] for x,y in zip(obs,refs)]
                    a=[list(map(med,zip(*x))) for x in blocks]
                    off,test,delta,stock=[st.mean(z) for z in zip(*a)]
                    cases=[-100*x[2]/x[0] for x in a]
                    paired=[]
                    independent=[]
                    for _ in range(draws):
                        samples=[rng.choices(t,k=len(t)) for t in blocks]
                        p,q,r,s=map(ordered_sum,zip(*(list(map(med,zip(*t))) for t in samples)))
                        paired.append(-100*r/p)
                        independent.append(100*(1-q/s))
                    paired.sort()
                    independent.sort()
                    lo,hi=int(draws*.025),int(draws*.975)
                    rows.append(dict(mode=mode,tx=tx,pct=pct,build=b,scenarios=len(names),
                        paired_rounds=sum(len(z) for z in blocks),off_us=off,tested_us=test,native_us=stock,
                        paired_delta_us=delta,paired_gain=-100*delta/off,paired_low=paired[lo],paired_high=paired[hi],
                        versus_native=100*(1-test/stock),vs_low=independent[lo],vs_high=independent[hi],
                        worst_case=names[cases.index(min(cases))],worst_paired_gain=min(cases),
                        lost5=sum(x<=-5 for x in cases),won5=sum(x>=5 for x in cases)))
    require(len(rows)==16*len(builds),'missing client summary')
    with (out/(stage+'-summary.csv')).open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
