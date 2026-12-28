"""Factorial contrasts, matched block orders and A/A sensitivity. Offline only."""
import random
from itertools import product
from pathlib import Path
from statistics import median, fmean
from allocperf import BUILDS, MODES, SHARES, read
from evidence import require
from weights import read as rows
from phases import save

ORDER=(0,1,1,0,1,0,0,1)
STATS=('stock','pooled','interaction','aa','paired','adjusted','ab','ba')

def matched(xs):
    """Eight blocks per protocol in a cluster. Pairs have identical key orders."""
    require(tuple(r[2] for r in xs)==ORDER,'paired block order')
    v=[r[3] for r in xs]
    ab=((v[0]-v[1])+(v[6]-v[7]))/2
    ba=((v[3]-v[2])+(v[5]-v[4]))/2
    return (fmean(v[j] for j in (1,2,4,7)), (ab+ba)/2, ab, ba)

def contrast(block):
    """One history. Medians use four matched rounds for each binary."""
    n,c,p,j=block
    t0,t1,t2,t3=(median(x[0] for x in z) for z in block)
    regular=t0-t1
    pooled=t2-t3
    aa=median(x[1] for x in p)
    paired=median(x[1] for x in j)
    adjusted=[median(x[i] for x in j)-median(x[i] for x in p) for i in (2,3)]
    return (regular,pooled,pooled-regular,aa,paired,paired-aa,*adjusted)

def interval(data,rng,draws=2000):
    # For 4 rounds resampled 4 times there are just 35 distinct multiplicity vectors.
    draws4=[tuple(sorted(code)) for code in product(range(4),repeat=4)]
    codes=sorted(set(draws4))
    dist=[]
    for block in data:
        val={idx:contrast([[b[i] for i in idx] for b in block]) for idx in codes}
        dist.append([val[idx] for idx in draws4])
    rates=[[] for _ in STATS]
    for _ in range(draws):
        v=[rng.choice(bank) for bank in dist]
        for i,col in enumerate(zip(*v)):
            rates[i].append(fmean(col))
    lows,highs=int(draws*.025),int(draws*.975)
    for col in rates:col.sort()
    return [(v[lows],v[highs]) for v in rates]

def run(root,out):
    d=Path(out)
    ref={(r['case'],r['mode'],int(r['pct'])):r for r in rows(d/'kperf-effects.csv')}
    data={}
    for (c,a,b,q),r in read(root,'kperf'):
        raw=r['catalog']['steps']['perf']['batches']
        for m,mode in enumerate(MODES):
            for pct in SHARES:
                data[mode,pct,c,b,q]=matched([v for v in raw if v[:2]==[m,pct]])
    names=sorted({key[2] for key in data})
    require(len(names)==12 and len(data)==12*4*4*4*4,'factorial')
    rng=random.Random(274153)
    result=[]
    units=[]
    for mode in MODES:
        for pct in SHARES:
            slices=[[[data[mode,pct,c,b,q] for q in range(4)] for b in BUILDS] for c in names]
            stats=[contrast(t) for t in slices]
            for c,values in zip(names,stats):
                r=ref[c,mode,pct]
                for i,field in enumerate(('decision_only_us','decision_after_memory_us','interaction_us')):
                    require(abs(float(r[field])-values[i])<1e-8,(mode,c,pct,field))
                units.append(dict(case=c,mode=mode,pct=pct,**dict(zip(STATS,values))))
            ranges=interval(slices,rng)
            item=dict(mode=mode,pct=pct)
            for key,vals,(lo,hi) in zip(STATS,zip(*stats),ranges):
                item.update({key:fmean(vals),key+'_low':lo,key+'_high':hi,key+'_positive':sum(v>0 for v in vals)})
            result.append(item)
    save(d,'kperf-contrasts.csv',result)
    save(d,'kperf-contrasts-by-case.csv',units)
    return result

def note(d):
    from costreport import TITLE
    from report import num
    data=rows(Path(d)/'kperf-contrasts.csv')
    lines=['### Storage, selection and order\n']
    add=lines.append
    add('For each history I compared selection savings with ordinary allocation (PG − kcache) and with reuse (kpool − kplus). The second saving minus the first is their interaction in µs. A positive value favours selection with reuse. This comparison alone cannot isolate any one function.\n')
    add('| Mode | Key 7 | Original storage | Reuse | Difference and interval | Positive differences |')
    add('|---|---:|---:|---:|---:|---:|')
    def fmt(x):return num(float(x),2)
    def band(r,k):return fmt(r[k])+' ('+fmt(r[k+'_low'])+' … '+fmt(r[k+'_high'])+')'
    for r in data:
        if r['pct'] in ('10','100'):
            add('| '+TITLE[r['mode']]+' | '+r['pct']+'% | '+fmt(r['stock'])+' | '+fmt(r['pooled'])+' | '+band(r,'interaction')+' | '+r['interaction_positive']+' of 12 |')
    add('')
    add('I compared two statement names in one backend on kplus, then subtracted the same comparison on kpool, where both run the same algorithm. The bias may differ by build. AB and BA pair blocks with the same key order. A keeps the original path and B enables selection. Each 120-call block has its own timer.\n')
    add('| Mode | Key 7 | Paired effect | A/A | Adjusted and interval | AB | BA |')
    add('|---|---:|---:|---:|---:|---:|---:|')
    for r in data:
        if r['mode'] in ('autocommit','pipe120'):
            add('| '+TITLE[r['mode']]+' | '+r['pct']+'% | '+fmt(r['paired'])+' | '+fmt(r['aa'])+' | '+band(r,'adjusted')+' | '+fmt(r['ab'])+' | '+fmt(r['ba'])+' |')
    add('')
    add('Both tables use µs per call. AB and BA use their own controls and separate medians, so their average can differ from the combined estimate. Intervals use the central 95% of 2,000 resamples of four rounds within each history, keeping builds together. Shares always ran in the order 0, 10, 50, 100%. AB and BA cannot test carryover between shares. See kperf-contrasts.csv and kperf-contrasts-by-case.csv.\n')
    return '\n'.join(lines)
if __name__=='__main__':
    import sys
    run(*sys.argv[1:])
