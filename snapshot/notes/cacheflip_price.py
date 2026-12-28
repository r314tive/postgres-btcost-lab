"""Read the old tid_only archives only. No server, no fitting, h=1.
Use python -B notes/cacheflip_price.py. Returns planner units, not time.
"""
import gzip
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import median

EVIDENCE = Path(__file__).resolve().parents[1] / 'evidence'
HEAP = 4.0125
RULES = ('base', 'btedgeonly', 'no_tail', 'risk', 'poisson')


def price(n, p, k, rule='risk'):
    """AM total before startup floor. Extra outputs for diagnostics."""
    m = p - 2
    v = min(m, k + 1)
    rho = k / m
    lam = (v - 1) * k / n
    tail = lam / (2 + lam)
    if rule == 'poisson':
        tail = 1 + math.expm1(-lam) / lam
    if rule == 'no_tail':
        tail = 0.0
    retained = (1 - min(1., rho) * tail) * max(0., min(1., 3 - rho))
    s = 1 + (v - 1) * retained
    f = n * (1 - retained)
    descent = .0025 * (math.ceil(math.log2(n)) + 100)
    return 4 * v + descent * s + .0075 * f, v, s, f


def regular_fixture(q, p):
    """Test-only oracle on nearly one group per leaf, NOT used in price().
    Assumes no failed sibling rechecks, one root, exactly one heap hit.
    Rows generated in round-robin order, possible singleton at end.
    """
    stride = q['actual'] - q['extra']
    full, rem = divmod(q['n'] - q['extra'], stride)
    leaf = q['L']
    m = p - 2
    assert stride == m + 1 and leaf / 2 < full < leaf and full + bool(rem) <= leaf
    ends = [i * full + min(i, rem) for i in range(1, stride)]
    if q['group'] == 'only-b8-d1':
        # Suggested future falsification. No timings for this data layout.
        sizes = [full + (i < rem) for i in range(stride)]
        assert sizes[86] == 258 and sizes[117] == 257
        assert 87 + stride * 257 == 32726 and 32726 != q['offsets'][7] + 8
        shifted = [e - int(87 <= i <= 117) for i, e in enumerate(ends, 1)]
        assert [e // leaf for e in ends if e % leaf == 0] == [86]
        assert all(e % leaf for e in shifted)
    cut = next((e // leaf for e in ends if e % leaf == 0), m)
    return cut, m + cut + 1, max(0, m - cut - 1) * leaf


def archives():
    for path in sorted(EVIDENCE.glob('tid_only-*.json.gz')):
        with gzip.open(path) as src:
            x = json.load(src)
        q = x['params']
        n, p, k = q['n'], x['physical'][-1]['relpages'], q['actual']
        assert p == q['target_pages'] and n == x['physical'][-1]['reltuples']
        assert next(a['n_distinct'] for a in x['stats'] if a['attname'] == 'tenant_id') == k
        plans = defaultdict(list)
        for part in x['parts']:
            for (kind, arm, key, rep), doc in zip(x['labels'], part['plans'], strict=True):
                if kind == 'forced' and rep >= 0:
                    plans[part['v'], key, arm].append(doc)
        for key in range(1, 9):
            def plan(arm, build='base'):
                runs = plans[build, key, arm]
                assert len(runs) == 6 and len({d['Plan']['Total Cost'] for d in runs}) == 1
                return runs[0]['Plan']

            times = {a: median(d['Execution Time'] * 1000 for d in plans['base', key, a])
                     for a in q['arms'][1:]}
            buffers = {a: plan(a)['Shared Hit Blocks'] for a in times}
            assert all(plan(a)['Shared Read Blocks'] == 0 for a in times)
            ca = plan('a')['Total Cost']
            si = plan('i')['Startup Cost']
            threshold = ca * (1.01 if plan('a')['Startup Cost'] > 1.01 * si else 1.)
            costs = {v: plan('i', v)['Total Cost'] for v in RULES[:2]}
            old = (2 * p + .00625 * n + .25 * min(k, n / 32)) * min(1., (k + 1) / p)
            assert abs(costs['btedgeonly'] - (old + HEAP)) < .0051
            for rule in RULES[2:]:
                costs[rule] = max(si, price(n, p, k, rule)[0]) + HEAP
            paths = {v: 'a' if threshold < ci else 'i' for v, ci in costs.items()}
            for v in RULES[:2]:
                assert plan('native', v)['Node Type'] == 'Index Scan'
                assert plan('native', v)['Index Name'] == plan(paths[v])['Index Name']
            # BI includes I plus bitmap CPU. AND includes I plus a second scan.
            assert plan('bi')['Total Cost'] >= costs['base'] - .01
            assert min(plan(a)['Total Cost'] for a in ('ai','ia')) > costs['base']
            assert plan('seq')['Total Cost'] > 1.01 * max(ca, *costs.values())
            assert plan('ba')['Total Cost'] > min(ca, max(costs.values()))
            searches = plan('i')['Index Searches']
            assert all((d['Plan']['Index Searches'], d['Plan']['Shared Hit Blocks']) ==
                       (searches, buffers['i']) for d in plans['base', key, 'i'])
            if q['stage'] != 'far':
                s0, b0, f0 = regular_fixture(q, p)
                if key == 8:
                    print('fixture', q['tag'], 'S,B,F', s0, b0, f0)
                assert (s0, b0) == (searches, buffers['i'])
            yield dict(tag=q['tag'], stage=q['stage'], block=q['block'], key=key, k=k,
                       n=n, p=p, costs=costs, threshold=threshold, paths=paths, times=times,
                       buffers=buffers, searches=searches, leaves=buffers['i'] - searches - 1)


def report(rows):
    assert len(rows) == 192
    for stage in ('edge', 'far', 'repeat', 'main'):
        for block in (8, 32, None):
            data = [x for x in rows if (block is None or block == x['block']) and
                    (x['stage'] != 'repeat' if stage == 'main' else x['stage'] == stage)]
            sums = []
            for name in RULES:
                picked = [x['times'][x['paths'][name]] for x in data]
                sums.append(sum(picked))
            print(stage, block, len(data), sums)
            if stage != 'main' or block: continue
            for name in RULES:
                ts = [x['times'][x['paths'][name]] for x in data]
                hits = sum(x['buffers'][x['paths'][name]] for x in data)
                worst = max((t/min(x['times'].values()), x['tag'], x['key'])
                            for t, x in zip(ts, data))
                print(name, 'hits', hits, 'worst', worst)
            flips = [x for x in data if x['paths']['risk'] != x['paths']['btedgeonly']]
            diffs = [(x['times'][x['paths']['risk']] - x['times'][x['paths']['btedgeonly']],
                      x['tag'], x['key']) for x in flips]
            print('changes vs scaled', len(flips), 'faster', sum(d[0]<0 for d in diffs),
                  'best/worst', min(diffs), max(diffs))
            for name in RULES:
                pairs = defaultdict(set)
                for x in data:
                    pairs[x['tag'][:-1],x['key']].add(x['paths'][name])
                print('across one cell',name,sum(len(v)>1 for v in pairs.values()))
    for row in rows:
        if row['key'] != 8: continue
        _,v,s,f = price(row['n'],row['p'],row['k'])
        print(row['tag'], 'observed V,S', row['leaves'], row['searches'],
              'model V,S,F', v,round(s,2),round(f), 'costs',
              [round(row['costs'][r],2) for r in RULES], 'A*', round(row['threshold'],2))
    print('tail contribution', [(x['tag'], x['key'], x['times']['a'] - x['times']['i'])
          for x in rows if x['paths']['risk'] != x['paths']['no_tail']])
    assert all(x['paths']['poisson'] == x['paths']['risk'] for x in rows)
    print(next(x for x in rows if x['tag']=='only-b8-d1-x1' and x['key']==8))


if __name__ == '__main__':
    report(list(archives()))
