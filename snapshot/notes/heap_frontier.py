"""Exact feasibility on a *simplified* cost tournament, from archived EXPLAIN.
Use Python >= 3.10, no PostgreSQL or third-party packages. Cost unit = 0.01.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction as F
import gzip
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1] / 'evidence'
ARMS = ('a', 'i', 'ba', 'bi', 'ai', 'ia', 'seq')


@dataclass
class Row:
    tag: str
    key: int
    block: int
    n: int
    matches: int
    x: int
    y: int
    h: dict
    s: dict
    c: dict
    t: dict
    native: str


def archive(stage):
    for path in sorted(ROOT.glob('stride_'+stage+'-*.json.gz')):
        with gzip.open(path) as f:
            data = json.load(f)
        q = data['params']
        if q['stage'] == 'anchor':
            continue
        ps = next(p['plans'] for p in data['parts'] if p['v'] == 'btstride')
        times, plans = defaultdict(list), {}
        for label, p in zip(data['labels'], ps, strict=True):
            a, k, trial, *is_meter = label
            if trial < 0 or any(is_meter):
                continue
            times[k, a].append(round(p['Execution Time'] * 1000))
            plans[k, a] = p['Plan']
        for k in range(1, 9):
            def price(p):
                return round(p['Total Cost']*100)
            assert all(len(times[k,a]) == q['reps'] for a in ARMS)
            assert plans[k,'ba']['Plans'][0]['Plan Rows'] == q['sizes'][k-1]
            t = {a: median(times[k,a]) for a in ARMS}
            c = {a: price(plans[k,a]) for a in ARMS}
            s = {a: round(plans[k,a]['Startup Cost']*100) for a in ARMS}
            x, y = [price(plans[k,a]['Plans'][0]) for a in ('ba', 'bi')]
            h = {a: c[a]-('a'in a)*x-('i'in a)*y for a in ARMS}
            assert s['seq'] == 0 and s['a'] in (29,41) and s['i'] == 29
            assert h['ai'] == h['ia'] > h['bi'] >= h['i']
            assert x >= 100 and y >= 100 and min(t.values()) > 0
            assert h['i']+100 < h['seq']/1.01
            plan = plans[k, 'native']
            native = [a for a in ARMS if plans[k,a]['Node Type'] == plan['Node Type']
                      and plans[k,a].get('Index Name') == plan.get('Index Name')
                      and price(plan) == c[a]]
            if len(native)>1:  # distinguish equal-cost bitmap nodes
                native = [a for a in native if plans[k,a]['Plans'][0].get('Index Name')
                          == plan['Plans'][0].get('Index Name')]
            assert len(native) == 1
            r = Row(q['tag'], k, q['block'], q['n'], q['sizes'][k-1], x, y, h, s, c, t, native[0])
            assert pick(r, x, y) == pick(r, x, y, reverse=True) == r.native
            yield r


def pick(r, x, y, delta=0, reverse=False):
    """Ordinary paths after Seq, one cheapest bitmap candidate last."""
    assert min(x, y) >= 100 and delta >= 0
    c = {a: r.h[a]+('a'in a)*x+('i'in a)*y for a in ARMS}
    c['ba'] += delta
    s = dict(r.s, ba=x, bi=y, ai=x+y+25, ia=x+y+25)

    def win(l, u):
        for v in (c, s):
            if 100*v[l] > 101*v[u]:
                return u
            if 100*v[u] > 101*v[l]:
                return l
        return l if c[l] <= c[u] else u

    d = 'seq'
    for a in (('a','i') if reverse else ('i','a')):
        d = win(d, a)
    bitmap = min(('ba', 'bi', 'ai' if x < y else 'ia'), key=c.get)
    return win(d, bitmap)


def reach(r, fuzzy=True, free_ba=False):
    """Closed-form existence tests with witness prices in centicosts."""
    h, S = r.h, r.h['seq']
    a, b = h['a'], h['ba']
    cap = F(100*S,101) if fuzzy else F(S)
    choices = {'seq':(2*S,2*S,0), 'i':(2*S,100,0)}
    if a+100 < cap:
        if free_ba:
            choices['a'] = (100,2*S,2*S)
        elif (10201*(a-b) < 100*S if fuzzy else a <= b):
            x = max(100, 100*(a-b)-b) if fuzzy else 100
            choices['a'] = (x,2*S,0)
    if a>b and b+100 < cap:
        choices['ba'] = ((max(100,cap-a)+cap-b)/2,2*S,0)
    if fuzzy:
        for a, params in choices.items():
            for rev in (True,False):
                assert pick(r, *params, reverse=rev) == a
    return tuple(sorted(choices))


def frontier(data, **options):
    best = total = missed = 0
    losses, groups = [], Counter()
    for r in data:
        actions = reach(r, **options)
        groups[actions] += 1
        t = r.t
        v, m = min(t[a] for a in actions), min(t.values())
        best += m
        total += v
        missed += v > m
        losses.append((F(v,m), r.tag, r.key, v, m))
    print(options, groups, 'us', best, total, 'misses', missed, 'worst', max(losses))


def cells(data, per_tid):
    """Intervals in beta, split at every change of the direct winner.
    For each row compare z=101*delta to m*beta+b for the bitmap choice.
    Beta and delta both use centicosts. Keep singleton breakpoints.
    """
    base = max(F(100,r.n) for r in data)
    points, events = {base}, []
    for r in data:
        A, S, H, B = r.c['a'], r.c['seq'], r.h['i'], r.c['ba']
        direct = 'a' if 101*A < 100*S else 'seq'
        cut_s = F(100*S-101*H, 101*r.n)
        cut_a = F((100 if r.s['i'] == r.s['a'] else 101)*A-100*H, 100*r.n)
        cut = min(cut_s, cut_a)
        if cut > base:
            points.add(cut)
        oracle = min(r.t.values())
        def cost(j):
            return F(r.t[j],oracle)
        def scale(value):
            return F(value,r.matches) if per_tid else value
        events.append((cut,cut_a<cut_s,
                       (cost('i'),cost('ba'),scale(100*r.n),scale(100*H-101*B)),
                       (cost(direct),cost('ba'),0,scale(100*r.c[direct]-101*B))))
    edges = sorted(points)
    for l,h in zip(edges, edges[1:]+[None]):
        for right in (l,h):
            mid = l+1 if right is None else (l+right)/2
            active = [before if mid<cut or (incl and mid==cut) else after
                      for cut,incl,before,after in events]
            yield l, right, active


def feasible(cells_, ratio, allow_delta):
    """Feasibility of a target ratio by eliminating delta exactly."""
    for lo,hi,events in cells_:
        lower = {0:0}
        upper = {}
        for rd,rb,m,b in events:
            if rd > ratio and rb > ratio:
                break
            if rb > ratio:
                lower[m] = max(b, lower.get(m,b))
            if rd > ratio:
                upper[m] = min(b, upper.get(m,b))
        else:
            # lower <= z < upper. Rational pairs encode affine forms.
            # When z=0 intersect the closed lower constraints separately.
            if not allow_delta and any(m*lo+b > 0 or
                    (hi!=lo and m and m*lo+b==0) for m,b in lower.items()):
                continue
            left,right = lo,hi
            if not allow_delta:
                for m,b in lower.items():
                    if m and (right is None or F(-b,m) < right):
                        right = F(-b,m)
                lower = {0:0}
            if lo != hi:
                ok = True
                for m,b in lower.items():
                    for n,d in upper.items():
                        if m==n and b>=d:
                            ok = False
                        elif m<n:
                            left = max(left,F(b-d,n-m))
                        elif m>n:
                            point = F(d-b,m-n)
                            right = point if right is None else min(right,point)
                if not ok or (right is not None and left>=right):
                    continue
                beta = left+1 if right is None else (left+right)/2
            else:
                beta = lo
            z = max(m*beta+b for m,b in lower.items())
            if all(z<m*beta+b for m,b in upper.items()):
                return beta,F(z,101)
    return None


def optimize(data, mode):
    allow_delta = mode != 'none'
    cs = list(cells(data,mode=='tid'))
    levels = sorted({F(r.t[a],min(r.t.values())) for r in data
                     for a in ('seq','i','a','ba')})
    l,h = -1,len(levels)-1
    while h>l+1:
        mid = (l+h)//2
        if feasible(cs,levels[mid],allow_delta) is None:
            l = mid
        else:
            h = mid
    beta,delta = feasible(cs,levels[h],allow_delta)
    assert l < 0 or feasible(cs,levels[l],allow_delta) is None
    def loss(r):
        a = pick(r,r.x,beta*r.n,delta*(r.matches if mode=='tid' else 1))
        return F(r.t[a],min(r.t.values())),r.tag,r.key,a
    worst = max(map(loss,data))
    assert worst[0] == levels[h]
    print('shared',mode,'beta',float(beta/100),'delta',float(delta/100),worst)
    return beta,delta


def examples(data):
    sample = [r for r in data if r.block == 32]
    def get(tag,k):
        return next(r for r in sample if r.tag == tag and r.key == k)
    u = get('short-b32-g3-k6017',3)
    v = get('mixed-b32-events-mix',8)
    for r in (u,v):
        assert r.s['i'] == r.s['a'] and 101*r.c['a'] < 100*r.h['seq']
        print('pair',r)
    cut = lambda r: F(r.c['a']-r.h['i'],100*r.n)
    lo = F(101*u.c['ba']-100*u.h['i'],10000*u.n)
    hi = F(101*(v.c['ba']-u.c['ba']),10000*(v.n-u.n))
    assert u.h['i']==v.h['i'] and hi < lo < cut(v) < cut(u)
    print('incompatible beta cuts', *map(float,(lo,hi,cut(v),cut(u))))
    for beta,delta,level in (('0.008','0',F(71,38)),('0.01295','0.292',F(66,38))):
        def loss(r):
            a = pick(r,r.x,100*F(beta)*r.n,100*F(delta)*r.matches)
            return F(r.t[a],min(r.t.values()))
        assert max(map(loss,sample)) == level
    for extra in (False,True):
        frontier(sample,free_ba=extra)


def main():
    history = {}
    for stage,n in (('train',96),('test',224)):
        data = list(archive(stage))
        assert len(data) == n
        print(stage,n,Counter(r.native for r in data))
        frontier(data,fuzzy=False)
        frontier(data)
        frontier(data,free_ba=True)
        if stage == 'test':
            examples(data)
        for block in (8,32,None):
            rows = [r for r in data if block is None or r.block == block]
            print('block',block)
            for extra in ('none','fixed','tid'):
                b,d = optimize(rows,extra)
                if stage == 'train':
                    history[block,extra] = b,d
                else:
                    b,d = history[block,extra]
                    def risk(r):
                        a = pick(r,r.x,b*r.n,d*(r.matches if extra=='tid' else 1))
                        return F(r.t[a],min(r.t.values()))
                    print('train witness on test', block, extra, max(map(risk,rows)))


if __name__ == '__main__':
    main()
