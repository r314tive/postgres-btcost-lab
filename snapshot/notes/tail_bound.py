"""Bounds for a truncated MCV list, synthetic scalar histograms and offline replay."""
from collections import Counter
import gzip
from itertools import product
import json
import math
from pathlib import Path
if __package__:
    from . import reuse_fresh as data, clock_model as model
else:
    import reuse_fresh as data, clock_model as model

ROOT = Path(__file__).resolve().parents[1] / 'evidence'


def bounds(d,s,c):
    """Given a present residual key, d positive counts of sum s, each <= c."""
    assert d >= 1 and d <= s <= d*c
    return max(1,s-(d-1)*c),min(c,s-d+1)


def scalar(counts,t):
    """Full sample, ordered integer keys, no NULLs or omitted wide values."""
    order = sorted((v for v in counts if counts[v]>1),key=lambda v:(-counts[v],v))
    common = {v:counts[v] for v in order[:t]}
    rest = counts-Counter(common)
    h = min(t+1,len(rest))
    if h < 2:
        return common,[]
    values = sorted(rest.elements())
    return common,[(i*(len(values)-1)//(h-1),values[i*(len(values)-1)//(h-1)]) for i in range(h)]


def rank_bounds(s,hist,v):
    left = max((i for i,k in hist if k<v),default=-1)
    right = min((i for i,k in hist if k>v),default=s)
    hits = [i for i,k in hist if k==v]
    return (hits[-1]-hits[0]+1 if hits else 0),right-left-1


def check_bounds():
    checked = 0
    for d,c in product(range(1,6),range(1,7)):
        mins,maxes,first = {},{},{}
        for seq in product(range(1,c+1),repeat=d):
            s = sum(seq)
            for table,y in ((mins,min(seq)),(maxes,max(seq)),(first,seq[0])):
                table.setdefault(s,set()).add(y)
            checked += 1
        for s in mins:
            low,high = bounds(d,s,c)
            assert first[s] == set(range(low,high+1))
            assert mins[s] == set(range(low,s//d+1))
            assert maxes[s] == set(range((s+d-1)//d,high+1))
    print('positive compositions checked:',checked)
    snapshots = []
    for tail in ({2:4,3:1,5:1},{2:3,3:2,5:1},{2:4,4:1,5:1}):
        rows = Counter({0:6,1:5,**tail})
        common,hist = scalar(rows,2)
        assert hist == [(0,2),(2,2),(5,5)] and rank_bounds(6,hist,3) == (0,2)
        snapshots.append((sum(rows.values()),len(rows),common,hist))
    assert snapshots[0] == snapshots[1] == snapshots[2]
    print('identical full-scan summaries, key 3 has 1, 2 or 0 rows:',snapshots[0])
    for seq in product(range(1,5),repeat=5):
        values = Counter(dict(zip((1,2,4,5,7),seq)))
        for t in (1,2,3,4):
            m,hist = scalar(values,t)
            if not hist:
                continue
            for v in range(9):
                if v not in m:
                    lo,hi = rank_bounds(sum(seq)-sum(m.values()),hist,v)
                    assert lo <= values[v] <= hi


def estimate(top,n,d,v,guard):
    keep = dict(list(top.items())[:32])
    if v in keep:
        return keep[v]
    extra = top.keys()-keep.keys()
    if guard and extra and not min(extra)<=v<=max(extra):
        keep = top
    return max(1,round((n-sum(keep.values()))/max(1,d-len(keep))))


def fixtures():
    changes = []
    total = 0
    for tag,q in data.jobs():
        with gzip.open(ROOT / f'reuse_test-{tag}.json.gz','rt',encoding='utf8') as f:
            rec = json.load(f)
        assert rec['setup'].startswith(data.fixture(q))
        n = q['n']
        assert n < 350*300
        cells,da,di = data._population(q)
        for col,name,size in ((0,'a',da),(1,'id',di)):
            counts = Counter()
            for a,i,r in cells:
                if not r:
                    continue
                if a:
                    counts[(a,i)[col]] += r
                else:
                    counts.update(20000+j%size for j in range(r))
            assert sum(counts.values()) == n
            top,hist = scalar(counts,350)
            stat = next(s for s in rec['stats'] if s['attname']==name)
            ndv = stat['n_distinct']
            assert len(counts) == round(-ndv*n if ndv<0 else ndv)
            assert list(top.values()) == [round(n*v) for v in stat['most_common_freqs']]
            assert len(hist) == (stat['hist'] or 0)
            for label,keys in data._probes(q).items():
                key = keys[col]
                raw,new = [estimate(top,n,len(counts),key,g) for g in (False,True)]
                assert new == max(1,counts[key])
                total += 1
                if raw != new:
                    changes.append((q['pair'],q['variant'],name,label,raw,new))
            if q['pair']==1 and q['variant']=='a_rich' and col==1:
                assert not hist and len(top)==50 and len(counts)==51
                prefix = list(top.items())[:32]
                rem = n-sum(v for _,v in prefix)
                assert rem == 26379 and bounds(19,rem,prefix[-1][1]) == (1,1466)
                assert min(list(top)[32:])==20029 and max(list(top)[32:])==20046
                swapped = counts.copy()
                swapped[101],swapped[20046] = swapped[20046],swapped[101]
                other,h = scalar(swapped,350)
                assert not h and swapped[101]==1465 and counts[101]==1
                assert list(other.items())[:32]==prefix and list(other.values())==list(top.values())
                replay(rec)
    assert total == 80 and len(changes)==4
    print('marginal frequencies, old to new:',total,changes)


def replay(rec):
    """freshreuse01 a_rich, width 100, no extra charge for long text."""
    plans = [d['Plan'] for label,d in zip(rec['labels'],rec['parts'][0]['plans'],strict=True)
             if label[0:2]==['cold_empty','adapt'] and label[3]==2 and label[4]=='R']
    assert len(plans)==5
    assert all((p['A estimate'],p['I estimate'],p['Groups'],p['Low'],p['High']) ==
               (10807,1388,8,2,5) for p in plans)
    pages = {r['relname']:r['relpages'] for r in rec['physical']}
    n,T,A,I,D,x,cap = rec['params']['n'],pages['t'],pages['t_a'],pages['t_by_id'],8,10807,16384*1024//176
    beta = model.rates()['trace']
    def route(y,f):
        z = max(1,round(x*y/n))
        def cost(arm):
            base = model.price(model.proxy(arm,(n,T,A,I,D,x,y,z,cap)),beta)
            r = x if arm in ('a','ba') else y if arm in ('i','bi') else z
            return base + f*4.8*(T if arm=='seq' else -T*math.expm1(-r/T))
        return min(model.c.CTRL,key=cost)
    winners = Counter()
    for y in range(1,1467):
        pair = route(y,0),route(y,1)
        assert pair == ('i', 'i' if y<=50 else 'ai')
        winners[pair] += 1
    print('adapt replay, y=1..1466, choices at f=0 and f=1:',winners)


if __name__ == '__main__':
    check_bounds()
    fixtures()
