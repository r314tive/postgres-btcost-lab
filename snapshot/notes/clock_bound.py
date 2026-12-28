"""Reproduce the two-action warm baselines and conditional cache risk offline."""
import gzip
import json
from fractions import Fraction as F
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1] / 'evidence'
NA, NI = 2198, 44588


def archive(tag, state):
    with gzip.open(ROOT / f'edge_{tag}-b8-{state}.json.gz', 'rt', encoding='utf8') as f:
        return json.load(f, parse_float=F)


def observations(state):
    x, ref = (archive(tag, state) for tag in ('time', 'fence'))
    assert ref['setup'].startswith(x['setup']) and x['stats'] == ref['stats']
    def layout(obj):
        return [{k: v for k, v in r.items() if k not in ('relfilenode','relallvisible')} for r in obj['physical']]
    assert layout(x) == layout(ref)
    print(state, 'relallvisible, time / fence', x['physical'][0]['relallvisible'], ref['physical'][0]['relallvisible'])
    tids = ref['aux']['tids']
    a = {(b,o) for b,o,fa,fi in tids if fa}
    i = {(b,o) for b,o,fa,fi in tids if fi}
    h = len({b for b,o in a})
    assert len(a) == NA and len(i) == NI and a & i == {(34,1)}
    assert len({b for b,o in i}) == 1584
    assert h == {'D':17, 'S':1574, 'U':23}[state]
    out = {}
    for build in ('base', 'bmturn'):
        parts = [p for p in x['parts'] if p['v'] == build]
        assert [len(p['plans']) for p in parts] == [11,11]
        times = []
        for p in parts:
            for d, key in zip(p['plans'], x['labels'], strict=True):
                assert key[:3] == [16384,'native','Q']
                plan = d['Plan']
                assert plan['Actual Rows'] == plan['Actual Loops'] == 1
                assert d['Planning']['Shared Read Blocks'] == plan['Shared Read Blocks'] == 0
                assert d['Planning']['Shared Hit Blocks'] == (0 if build == 'base' else 6)
                if build == 'base':
                    assert plan['Node Type'] == 'Index Scan' and plan['Index Name'] == 't_a'
                    assert plan['Rows Removed by Filter'] == NA-1
                    assert plan['Shared Hit Blocks'] == h+11
                else:
                    assert plan['Node Type'] == 'Bitmap Heap Scan'
                    assert plan['Lossy Heap Blocks'] == 0 and plan['Exact Heap Blocks'] == 1
                    assert plan['Shared Hit Blocks'] == 189
                    node, = plan['Plans']
                    assert node['Node Type'] == 'BitmapAnd'
                    assert [(n['Index Name'], n['Actual Rows'], n['Shared Hit Blocks'])
                            for n in node['Plans']] == [('t_a',NA,11), ('t_by_id',NI,177)]
                t, e = (1000*F(d[name+' Time']) for name in ('Planning','Execution'))
                times.append((t+e,e,t))
        out[build] = tuple(median(col) for col in zip(*times))
    return h, out['base'], out['bmturn']


def risk(low, high):
    """Return pure factor, chance of A, and randomized factor for C_A/C_AND."""
    u, v = max(0, high-1), max(0, 1/low-1)
    p = v/(u+v) if u+v else F(1)
    assert p*u == (1-p)*v
    return 1+min(u,v), p, 1+p*u


def bounded(a,b,h,cap,ns=0,subset=False):
    """Box of page surcharges in us and of extra TID charges in ns."""
    assert min(cap, ns) >= 0
    ratios = []
    for z in (0,F(ns,1000)):
        for y in (0,F(cap)):
            for extra in ((0,F(cap)) if subset else (y,)):
                ratios.append((a+NA*z+y+(h-1)*extra)/(b+(NA+NI)*z+y))
    return risk(min(ratios),max(ratios))


def numbers(*values):
    return ' '.join(f'{float(v):.6f}' for v in values)


def simplex3(rows):
    """Minimize the largest of three linear functions over a probability triangle."""
    from itertools import combinations
    # Lines in p_A, p_AND. Include the simplex edges and ties of two risks.
    lines = [(1,0,0), (0,1,0), (1,1,1)]
    for left,right in combinations(rows,2):
        a,b,c = (u-v for u,v in zip(left,right))
        lines.append((a-c,b-c,-c))
    vertices = []
    for (a,b,c),(d,e,f) in combinations(lines,2):
        det = a*e-b*d
        if not det:
            continue
        x,y = F(c*e-b*f,det), F(a*f-c*d,det)
        prob = (x,y,1-x-y)
        if min(prob) >= 0:
            loss = max(sum(p*r for p,r in zip(prob,row)) for row in rows)
            vertices.append((loss,prob))
    return min(vertices)


def seven(a,b,seq,h,ns):
    """Seven forced paths reduced to A, the faster AND order, Seq. No page cap."""
    z = F(ns,1000)
    assert z >= 0
    rows = [(a,b,seq), (a+NA*z,b+(NA+NI)*z,seq), (h,1,1608)]
    norm = [tuple(F(v,min(row)) for v in row) for row in rows]
    pure = min(max(col) for col in zip(*norm))
    at,bt,_ = rows[1]
    assert bt/at >= b/a and seq/a < 1608
    assert pure == min(max(h,at/seq), bt/min(at,seq), 1608)
    mixed,p = simplex3(norm)
    dual,_ = simplex3([tuple(-v for v in col) for col in zip(*norm)])
    assert 1 <= mixed == -dual <= pure
    return pure,mixed,p


def same_build(state, h):
    """Optional independent reference from the seven forced base paths."""
    with gzip.open(ROOT / f'clock_train-b8-{state}.json.gz','rt',encoding='utf8') as f:
        x = json.load(f,parse_float=F)
    assert x['setup'].startswith(archive('time',state)['setup'])
    part, = x['parts']
    assert part['v'] == 'base'
    expected = dict(a=h+11, ba=h+11, i=1761, bi=1761, ai=189, ia=189, seq=1608)
    costs = {}
    for arm, hits in expected.items():
        obs = {}
        for (m,key,action,i,pos,n),d in zip(x['labels'],part['plans'],strict=True):
            if (m,key,action) != (16384,'Q',arm) or i < 0:
                continue
            plan = d['Plan']
            assert n == plan['Actual Rows'] == 1 and plan['Shared Read Blocks'] == 0
            assert plan['Shared Hit Blocks'] == hits
            if arm in ('a','i'):
                assert plan['Node Type'] == 'Index Scan'
                assert plan['Index Name'] == ('t_a' if arm=='a' else 't_by_id')
            elif arm == 'seq':
                assert plan['Node Type'] == 'Seq Scan'
            else:
                assert plan['Node Type'] == 'Bitmap Heap Scan' and plan['Lossy Heap Blocks'] == 0
                assert plan['Exact Heap Blocks'] == dict(ba=h,bi=1584,ai=1,ia=1)[arm]
                node, = plan['Plans']
                children = node['Plans'] if arm in ('ai','ia') else [node]
                assert [z['Index Name'] for z in children] == [
                    't_a' if letter == 'a' else 't_by_id' for letter in arm if letter != 'b']
            assert pos not in obs
            obs[pos] = 1000*F(d['Execution Time'])
        assert sorted(obs) == list(range(8))
        costs[arm] = median(obs.values())
    best = min(('ai','ia'),key=costs.get)
    a, b = costs['a'], costs[best]
    assert a < costs['ba'] and a < b < min(costs[x] for x in ('seq','i','bi'))
    assert h <= 1584 and NA < NI
    print('  base E', *(f'{x}={float(y)}' for x,y in costs.items()))
    print('  seven, winner vs a / tie / pure / p(A) / mixed', best,
          numbers((b-a)/(h-1), *risk(a/b,F(h))))
    seq = costs['seq']
    first_seq = 1000*(seq-a)/NA
    assert seq < a*1608 and a+NA*first_seq/1000 == seq
    print('  first possible Seq tie at x=0 (ns/TID)', numbers(first_seq))
    for t in (0, first_seq):
        z = F(t,1000)
        low = (a+NA*z)/(b+(NA+NI)*z)
        pure,p,mixed = risk(low,F(h))
        assert seven(a,b,seq,h,t)[:2] == (pure,mixed)
    # At this exact cap the worst factor of A reaches that of Seq.
    cap = 1000*(1608*seq-a)/NA
    pure,mixed,p = seven(a,b,seq,h,cap)
    assert pure == 1608
    print('  pure A/Seq minimax tie cap (ns/TID)', numbers(cap))
    if h*NA < NA+NI:
        switch = 1000*(h*a-b)/(NA+NI-h*NA)
        assert 0 < switch < first_seq
        low = (a+NA*switch/1000)/(b+(NA+NI)*switch/1000)
        assert risk(low,F(h)) == (h, F(1,2), F(h+1,2))
        print('  unbounded page price, pure minimax change (ns/TID)', numbers(switch))


def run():
    for state in 'DSU':
        h, (a,ae,ap), (b,be,bp) = observations(state)
        print(state, h, 'P+E / E / P (us)', a, ae, ap, '|', b, be, bp)
        assert 0 < F(NA,NA+NI) < a/b < 1 and a*h > b
        tie = (b-a)/(h-1)
        slope = F(NI,1000*(h-1))
        cap = (b*b-a*a)/(a*h-b)
        cap_sub = (b*b-a*a)/(a*(h-1))
        assert bounded(a,b,h,tie) == (1,1,1)
        for limit, mode in ((cap,False),(cap_sub,True)):
            assert bounded(a,b,h,limit,subset=mode) == (b/a,F(1,2),(1+b/a)/2)
        print('  tie / slope / execution tie / cap / subset cap', numbers(
            tie, slope, (be-ae)/(h-1), cap, cap_sub))
        print('  price unknown: pure, p(A), mixed', numbers(*risk(a/b,F(h))))
        print('  price + TID unknown: pure, p(A), mixed', numbers(*risk(F(NA,NA+NI),F(h))))
        print('  variable subset: pure AND', numbers(b/a))
        if (ROOT / f'clock_train-b8-{state}.json.gz').exists():
            same_build(state,h)


if __name__ == '__main__':
    run()
