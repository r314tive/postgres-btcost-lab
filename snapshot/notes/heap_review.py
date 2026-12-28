"""Reconstruct single-index heap terms offline in the tiny-table test protocol.
Run python -B notes/heap_review.py [family [build [stage]]] from work/next.
Input: default cost parameters, one pass, exact bitmap, two equalities, no parallelism.
A and BA must be forced over t_a, using the same IndexPath price.
"""
from collections import defaultdict, Counter
import gzip
import json
from math import ceil, floor, sqrt
from pathlib import Path
from statistics import median
import sys
import struct

EVIDENCE = Path(__file__).resolve().parents[1] / 'evidence'
ARMS = ('a', 'ba', 'i', 'bi', 'ai', 'ia', 'seq')

def real4(x):
    return struct.unpack('=f', struct.pack('=f', x))[0]

def io(p, t, r=4., s=1.):
    return r*p if p < 2 else p*(r-(r-s)*sqrt(p/t))

def ceiling(p, t, r=4., s=1.):
    """Least nondecreasing majorant on integer page counts."""
    if p < 2 or r <= s:
        return io(p, t, r, s)
    peak = min(p, max(2, t*(2*r/(3*(r-s)))**2))
    return max(r, io(floor(peak), t, r, s), io(ceil(peak), t, r, s))

def pages(m, t):
    return min(t, ceil(2*t*m/(2*t+m)))

def rows(family, version, stage=None):
    if not family.replace('_','').isalnum():
        raise ValueError(family)
    for path in sorted(EVIDENCE.glob(family + '-*.json.gz')):
        with gzip.open(path) as src:
            x = json.load(src)
        q = x['params']
        if q.get('stage') == 'anchor' or (stage and q.get('stage') != stage):
            continue
        physical = next(r for r in x['physical'] if r['relname'] == 't')
        t, n = physical['relpages'], physical['reltuples']
        st = next(r for r in x['stats'] if r['attname'] == 'a')
        corr = real4(st['correlation'])
        parts = [v for v in x['parts'] if v['v'] == version]
        assert len(parts) == 1
        samples = defaultdict(lambda: defaultdict(list))
        for label, doc in zip(x['labels'], parts[0]['plans'], strict=True):
            arm, key, rep, *counter = label
            if (not counter or counter == [0]) and rep >= 0 and arm in ARMS:
                samples[key][arm].append(doc)
        for key, docs in sorted(samples.items()):
            assert set(docs) == set(ARMS)
            a, ba = (docs[j][0]['Plan'] for j in ('a', 'ba'))
            assert a['Actual Loops'] == ba['Actual Loops'] == 1
            assert not a['Parallel Aware'] and not ba['Parallel Aware']
            assert a['Node Type'] == 'Index Scan' and a['Index Name'] == 't_a'
            assert ba['Node Type'] == 'Bitmap Heap Scan' and not ba['Lossy Heap Blocks']
            child, = ba['Plans']
            assert child['Index Name'] == 't_a'
            m = child['Plan Rows']
            p = pages(m, t)
            live = child['Actual Rows']
            common = child['Total Cost']
            cpu_a = .0125*m
            cpu_b = .015*m+.00025*a['Plan Rows']
            ha = a['Total Cost'] - common - cpu_a
            hb = io(p, t)
            hj = ceiling(p, t)
            # MCV data in pg_stats is rounded by its text printer.
            freq = next((real4(f) for f in st['most_common_freqs'] or [] if round(real4(f)*n) == m), m/n)
            raw_a = (1-corr**2)*4*p + corr**2*(3+ceil(freq*t))
            assert abs(ha - raw_a) <= .0101, (path, key, 'A', ha, raw_a)
            assert abs(ba['Total Cost']-common-hb-cpu_b) <= .0101, (path, key, 'BA')
            cost = {k: v[0]['Plan']['Total Cost'] for k, v in docs.items()}
            us = {k: median(d['Execution Time'] for d in v)*1000 for k, v in docs.items()}
            # Only BA can have >1 estimated heap page on these seven paths.
            # Approximate with displayed costs, not the native optimizer's path pruning.
            monotone = dict(cost)
            monotone['ba'] += hj-hb
            ordered = dict(cost)
            ordered['a'] -= max(0., ha-hb)
            new = dict(cost)
            new['ba'] += hj-hb
            new['a'] -= max(0., ha-hj)
            yield dict(tag=q['tag'], block=q['block'], k=key, t=t, n=n, rho=corr, m=m,
                       actual=live, heap=ba['Exact Heap Blocks'], p=p, common=common, ha=ha,
                       ha_model=raw_a, hb=hb, hj=hj, cpu_a=cpu_a, cpu_b=cpu_b, cost=cost,
                       new=new, ordered=ordered, monotone=monotone, us=us, equal_buffers=a['Shared Hit Blocks']+a['Shared Read Blocks']
                       ==ba['Shared Hit Blocks']+ba['Shared Read Blocks'])

def report(data):
    if not data:
        raise ValueError("No matching cases")
    print('positions', len(data), 'tables', len({r['tag'] for r in data}))
    print('same blocks', sum(r['equal_buffers'] for r in data),
          'A IO reconstructed', sum(abs(r['ha_model']-r['ha']) < .0101 for r in data),
          'accurate rows', sum(r['m'] == r['actual'] for r in data),
          'lifted tail', sum(r['hj'] > r['hb']+1e-8 for r in data))
    print('BA priced lower', sum(r['cost']['ba'] < r['cost']['a'] for r in data),
          'BA faster', sum(r['us']['ba'] < r['us']['a'] for r in data),
          'BA priced lower and slower', sum(r['us']['ba'] > r['us']['a']
          and r['cost']['ba'] < r['cost']['a'] for r in data))
    for block in (8, 32, None):
        xs = [r for r in data if not block or r['block'] == block]
        if not xs:
            continue
        for arms in (ARMS[:2], ARMS):
            def choice(r, field):
                return min(arms, key=r[field].get)
            def time(r, field):
                return r['us'][choice(r, field)]
            print(block, len(arms), 'forced totals us (base, monotone, ordered, joint, fastest)',
                  *[round(sum(time(r, k) for r in xs), 1) for k in ('cost', 'monotone', 'ordered', 'new', 'us')],
                  'changes', dict(Counter((choice(r, 'cost'), choice(r, 'new'))
                  for r in xs if choice(r, 'cost') != choice(r, 'new'))))
    pairs = []
    for tag in {r['tag'] for r in data}:
        group = sorted((r for r in data if r['tag'] == tag), key=lambda r:r['m'])
        for a,b in zip(group,group[1:]):
            if b['m'] > a['m'] and b['cost']['ba'] < a['cost']['ba']:
                pairs.append((a['cost']['ba']-b['cost']['ba'], tag, a['k'], b['k'],
                              a['cost']['ba'], b['cost']['ba']))
    print('BA cost inversions',len(pairs),max(pairs,default=None))
    if pairs:
        _,tag,k,j,_,_ = max(pairs)
        for r in data:
            if r['tag'] == tag and r['k'] in (k,j):
                print(r['tag'], r['k'], 'm P heap actual H_BA total us',
                      r['m'],r['p'],r['heap'],round(r['hb'],4),r['cost']['ba'],r['us']['ba'])
    for r in data:
        if r['tag'] == 'short-b32-g3-k6017' and r['k'] == 3:
            print(r)

def verify():
    for rpc in (0.8, 1., 1.1, 3., 4., 8.):
        for t in range(1, 301):
            peak = 0.
            for p in range(1, t + 1):
                peak = max(peak, io(p, t, rpc))
                assert abs(peak - ceiling(p, t, rpc)) < 1e-8

if __name__ == '__main__':
    verify()
    report(list(rows(sys.argv[1] if len(sys.argv)>1 else 'stride_test',
                     sys.argv[2] if len(sys.argv)>2 else 'btstride',
                     sys.argv[3] if len(sys.argv)>3 else None)))
