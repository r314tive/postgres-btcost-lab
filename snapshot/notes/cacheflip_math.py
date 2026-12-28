"""CachedPlanSource recurrence for the archived tid_only client.

python -B notes/cacheflip_math.py [--sessions] [--tables]
Standard library. Read only evidence/tid_only-*.json.gz.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction as F
import gzip
from itertools import combinations, permutations
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1] / 'evidence'
C, G, A = 'force_custom_plan', 'force_generic_plan', 'auto'
VERSIONS = ('base', 'btedgeonly')


@dataclass
class Session:
    tag: str
    stage: str
    version: str
    boot: int
    run: int
    mode: str
    keys: tuple
    nanos: tuple
    observed: tuple
    custom: dict
    generic: int
    paths: dict


def simulate(mode, keys, custom, generic, fee=500):
    """Integer hundredths of cost. The decision never sees the counters."""
    total = n = 0
    bounds = []
    calls = ''
    for key in keys:
        if mode == A and n >= 5:
            # Required fee to make the strict generic inequality hold.
            bounds.append(F(n*generic-(total-n*fee), 100*n))
        if mode == C or (mode == A and (n < 5 or total <= n*generic)):
            n += 1
            total += custom[key]+fee
            calls += 'C'
        else:
            calls += 'G'
    return calls, bounds


def predict(r, fee=500):
    return simulate(r.mode, r.keys, r.custom, r.generic, fee)


def read():
    for source in sorted(ROOT.glob('tid_only-*.json.gz')):
        with gzip.open(source) as stream:
            data = json.load(stream)
        q = data['params']
        assert q['runs'] == 15 and q['reps'] == 3
        assert q['order'] == q['order'][::-1]
        assert sorted(q['order'][:2]) == list(VERSIONS)
        check_generic = set()
        for j, part in enumerate(data['parts']):
            version = part['v']
            assert version == q['order'][j]
            costs = defaultdict(list)
            paths = {}
            client = defaultdict(list)
            observed = {}
            for (kind,i,mode,k), doc in zip(data['labels'], part['plans'], strict=True):
                p = doc['Plan']
                if kind == 'client':
                    if k:
                        assert p['n'] == 1 and p['ns'] > 0
                        client[mode,i].append((k,p['ns']))
                    else:
                        observed[mode,i] = p['C'], p['G']
                elif i == 'native' and k >= 0:
                    # For EXPLAIN, the label is kind, arm, parameter, trial.
                    assert p['Node Type'] == 'Index Scan'
                    a = {'t_a':'A', 't_by_id':'I'}[p['Index Name']]
                    assert paths.setdefault((kind,mode),a) == a
                    costs[kind,mode].append(round(100*p['Total Cost']))
            for (kind,k), values in costs.items():
                assert len(values) == (3 if kind=='forced' else 1)
                assert len(set(values)) == 1
            custom = {k:costs['forced',k][0] for k in range(1,9)}
            check_generic.update(costs['generic',k][0] for k in range(1,9))
            assert all(paths['generic',k] == 'I' for k in range(1,9))
            assert len(check_generic) == 1
            generic, = check_generic
            assert client.keys() == observed.keys() and len(client)==46
            for (mode,i), calls in client.items():
                keys,nanos = zip(*calls)
                assert sorted(keys)==list(range(1,9))
                yield Session(q['tag'],q['stage'],version,j//2,i,mode,keys,
                              nanos,observed[mode,i],custom,generic,paths)


def replay(all_rows):
    errors = 0
    lower, upper = [], []
    for r in all_rows:
        calls,bounds = predict(r)
        counts = calls.count('C'), calls.count('G')
        assert counts == r.observed, (r, calls)
        if '--sessions' in sys.argv:
            print(r.tag,r.version,r.boot,r.run,r.mode,''.join(map(str,r.keys)),
                  calls,counts,r.observed)
        if r.mode != A:
            continue
        errors += predict(r,0)[0] != calls
        for b,call in zip(bounds,calls[5:],strict=True):
            (lower if call=='G' else upper).append(b)
    print('validated',len(all_rows),'no-fee errors',errors,
          'fee interval',max(lower),min(upper))
    assert (len(all_rows), errors, max(lower), min(upper)) == (4416,158,F(2929,600),F(3719,700))
    assert max(lower)+F(1,100)<5<min(upper)-F(1,100)


def counts(rows):
    for stage in ('all','fresh','repeat'):
        grouped = defaultdict(dict)
        for r in rows:
            if r.mode != A or (stage!='all' and (r.stage=='repeat') != (stage=='repeat')):
                continue
            grouped[r.tag,r.boot,r.run,r.keys][r.version] = r.observed[1]
        hist = Counter(tuple(d[v] for v in VERSIONS) for d in grouped.values())
        print(stage, 'matched generic counts', sorted(hist.items()))
        for v in VERSIONS:
            values = [d[v] for d in grouped.values()]
            print(v,'sessions',len(values),'hist',sorted(Counter(values).items()),
                  'generic uses',sum(values))


def enumerate_orders(rows):
    """Every sorted initial 5-set and ordered tail has 5! preimages."""
    cases = {}
    for r in rows:
        key = r.tag,r.version
        assert cases.setdefault(key,(r.custom,r.generic)) == (r.custom,r.generic)
    sums = Counter()
    ambiguous = 0
    for (tag,version), (custom,generic) in sorted(cases.items()):
        hist = Counter()
        for first in combinations(range(1,9),5):
            for tail in permutations(sorted(set(custom)-set(first))):
                calls,bounds = simulate(A,first+tail,custom,generic)
                ambiguous += any(abs(b-5) <= F(1,100) for b in bounds)
                hist[calls.count('G')] += 1
        assert sum(hist.values()) == 336
        if tag.startswith('only-'):
            sums[version] += F(sum(k*n for k,n in hist.items())*30,336)
        if len(hist)>1:
            print('orders',tag,version,[hist[j] for j in range(4)])
        if (tag,version)==('only-b32-d2-x0','base'):
            for tail in ((7,2,8),(2,7,8)):
                args = (1,3,4,5,6)+tail
                calls,bounds = simulate(A,args,custom,generic)
                print('same five',args,calls,[float(5-b) for b in bounds])
    print('expected generic calls on fresh, uniform permutations',sums,
          'orders uncertain from rounding',ambiguous)


def latency(rows):
    samples, perkey = defaultdict(list), defaultdict(list)
    by_round = {}
    for r in rows:
        samples[r.tag,r.version,r.mode].append(sum(r.nanos))
        by_round[r.tag,r.version,r.mode,r.boot,r.run] = sum(r.nanos)
        for key,ns in zip(r.keys,r.nanos):
            perkey[r.tag,r.version,r.mode,key].append(ns)
    for name,d in (('eight',samples),('key',perkey)):
        ratios = defaultdict(list)
        for (t,v,m,*rest),values in d.items():
            if m!=C:
                continue
            times = [d[(t,v,mode,*rest)] for mode in (C,G,A)]
            assert all(len(rr)==30 for rr in times)
            c,g,a = [median(rr)/1000 for rr in times]
            ratios[v].append((g/c,t,rest,c,g,a))
            if '--tables' in sys.argv and not rest:
                print(t,v,'custom generic auto',c,g,a)
        for v,rr in ratios.items():
            print(name,v,'min and max G/C',min(rr),max(rr))
            if name != 'eight':
                continue
            for t in (min(rr)[1],max(rr)[1]):
                diffs = [(by_round[t,v,G,j,i]-by_round[t,v,C,j,i])/1000
                         for j in (0,1) for i in range(15)]
                print('paired G-C',t,median(diffs),'generic wins',sum(x<0 for x in diffs))
            fresh = [x for x in rr if x[1].startswith('only-')]
            print('fresh total',v,[round(sum(x[j] for x in fresh),2) for j in (3,4,5)])
            print('fresh total of fastest forced mode',v,
                  round(sum(min(x[3],x[4]) for x in fresh),2))
            for j,mode in ((3,C),(4,G)):
                print('worst auto /',mode,v,max((x[5]/x[j],x[1],x[5],x[j]) for x in fresh))


def fee_conflict(rows):
    # The easiest prefix of a given size contains the largest custom costs.
    # The hardest contains the smallest. Descending and ascending orders
    # respectively realize these optima simultaneously at every prefix.
    for tag in ('only-b8-d1-x0','only-b8-d3-x1','only-b32-d0-x1'):
        sample = [r for r in rows if r.tag == tag and r.version == 'btedgeonly']
        generic = sample[0].generic
        prices = sorted(sample[0].custom.values())
        def threshold(seq):
            return min(F(n*generic-sum(seq[:n]),100*n) for n in (5,6,7))
        easy, hard = threshold(prices[::-1]), threshold(prices)
        print('at least one generic, fee must exceed',tag, easy,hard,float(easy),float(hard))
        pairs = defaultdict(dict)
        for r in sample:
            pairs[r.boot,r.run,r.keys][r.mode] = sum(r.nanos)
        assert len(pairs) == 30
        for mode, other in ((G,C),(A,C),(A,G)):
            diffs = [(v[mode]-v[other])/1000 for v in pairs.values()]
            print(mode, 'minus',other, median(diffs), 'positive',sum(d>0 for d in diffs))


def main():
    all_rows = list(read())
    replay(all_rows)
    measured = [r for r in all_rows if r.run>=0]
    assert len(measured)==4320
    counts(measured)
    enumerate_orders(measured)
    latency(measured)
    fee_conflict(measured)


if __name__ == '__main__':
    main()
