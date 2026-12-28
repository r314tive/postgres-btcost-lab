"""Warm price extraction and exact finite-horizon comparison. Standard library only."""
from fractions import Fraction as F
from collections import defaultdict
from functools import lru_cache
import gzip
import sys
from itertools import product
import json
from math import prod
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1] / 'evidence'


def prices(tag):
    name, = ROOT.glob(f'cache_all-{tag}-*.json.gz')
    with gzip.open(name, 'rt', encoding='utf8') as f:
        x = json.load(f, parse_float=F)
    base, = [v for v in x['parts'] if v['v'] == 'base']
    costs = defaultdict(list)
    prep = {True: [], False: []}
    starts = set()
    for (kind,mode,start,pos,key),d in zip(x['labels'],base['plans'],strict=True):
        node = d['Plan']
        if mode == 'auto' and kind == 'counters':
            assert node['custom'] == min(5,pos) and node['generic'] == max(0,pos-5)
            if pos == 25:
                starts.add(start)
        if kind != 'execution' or key not in ('peak','rare'):
            continue
        if pos < (6 if mode == 'auto' else 2):
            continue
        assert d['Planning']['Shared Read Blocks'] == node['Shared Read Blocks'] == 0
        assert node['Actual Rows'] == 1
        planning = 1000*F(d['Planning Time'])
        if mode == 'auto':
            prep[pos==6].append(planning)
            continue
        assert mode in ('force_custom_plan','force_generic_plan')
        custom = mode == 'force_custom_plan'
        if tag == 's14' or (key == 'peak' and custom):
            assert node['Index Name'] == 't_by_id'
            assert node['Shared Hit Blocks'] == (37 if tag == 's14' else 70)
        else:
            assert node['Node Type'] == 'Bitmap Heap Scan' and not node['Lossy Heap Blocks']
            assert node['Plans'][0]['Index Name'] == 't_a'
            assert node['Exact Heap Blocks'] == (1588 if key == 'peak' else 1)
        costs[key,custom].append(planning+1000*F(d['Execution Time']))
    assert len(starts) == 9 and [len(prep[i]) for i in [True,False]] == [6,119]
    for k,target in [('peak',85),('rare',65)]:
        assert all(len(costs[k,c]) == target for c in (True,False))
    p,r,gp,gr = (median(costs[k,c]) for c in (True,False) for k in ('peak','rare'))
    first,later = [median(prep[i]) for i in (True,False)]
    print(tag,'C(P,R), G(P,R), auto planning first/reuse, K:',p,r,gp,gr,first,later,first-later)
    return r-gr,gp-p,first-later


def rising(a,n):
    return prod(range(a,a+n))


def solve(a,b,fee,extra,reset,q,h=8,u=2,v=6):
    """Expected cost minus always-custom. Commit once before seeing next argument."""
    @lru_cache(None)
    def commit(n,i,j):
        if not n:
            return F(0)
        peaks = F(n*i,i+j)
        events = peaks if reset else 1-F(rising(j,n),rising(i+j,n))
        return fee-n*a+(a+b)*peaks+extra*q*events

    @lru_cache(None)
    def bellman(n,i,j):
        if not n:
            return F(0)
        wait = (i*bellman(n-1,i+1,j)+j*bellman(n-1,i,j+1))/(i+j)
        return min(commit(n,i,j),wait)

    # Independent check on all argument histories and both initial states.
    mass = fixed = stopped = F(0)
    for seq in product((0,1),repeat=h):
        t = sum(seq)
        prob = F(rising(u,t)*rising(v,h-t),rising(u+v,h))
        mass += prob
        i,j = u,v
        start = 0
        for start,k in enumerate(seq):
            if commit(h-start,i,j) == bellman(h-start,i,j):
                break
            i += k
            j += 1-k
        else:
            start = h
        for cold,weight in [(True,q),(False,1-q)]:
            def actual(ix):
                if ix == h:
                    return F(0)
                count = sum(seq[ix:])
                reads = count if reset else int(count>0)
                return fee+count*b-(h-ix-count)*a+extra*cold*reads
            fixed += prob*weight*actual(0)
            stopped += prob*weight*actual(start)
    assert mass == 1 and fixed == commit(h,u,v)
    assert stopped == bellman(h,u,v) <= min(0,fixed)
    return fixed,stopped


def main(extra=F(100)):
    assert extra >= 0
    a,b,k = prices('s09')
    assert (a,b,k) == (89,183,41)
    r,p,f = prices('s14')
    assert (r,p,f) == (77,-78,F(79,2)) and f < min(r,-p)
    print('warm s09 peak share thresholds n=1,2,8,ready:',
          *((a-k/n)/(a+b) for n in (1,2,8)),a/(a+b))
    assert solve(a,b,k,extra,True,F(0),h=1)[0] == 20
    assert solve(a,b,k,extra,True,F(0),h=2)[0] == -1
    assert solve(a,b,F(0),extra,True,F(0),h=1)[0] == -21
    q = F(3,4)
    for reset in (True,False):
        def calc(prior,**kw):
            return solve(a,b,k,extra,reset,prior,**kw)
        warm = calc(F(0))
        cold = calc(F(1))
        hidden = calc(q)
        def value(pair,i):
            return min(0,pair[i])
        info = tuple(value(hidden,i)-(1-q)*value(warm,i)-q*value(cold,i) for i in (0,1))
        assert min(info) >= 0
        if extra == 100:
            assert info == ((F(127,4),F(1667,165)) if reset else (F(0),F(47,24)))
        print('reset' if reset else 'once', 'fixed / optimal stopping:')
        for name,value in [('warm',warm),('cold',cold),('hidden',hidden),('information',info)]:
            print(name,*value, *(round(float(z),6) for z in value))
        assert hidden[0] == -127 + q*extra*(2 if reset else F(4,5))
        assert calc(q,h=0) == (0,0)
        assert calc(q,h=1)[1] == min(0,calc(q,h=1)[0])
    all_p = F(rising(2,8),rising(8,8))
    gate = -6*a+k*(1-all_p)
    assert all_p == F(1,715) and k<a
    print('with argument known, G for R only:',gate,float(gate))


if __name__ == '__main__':
    main(*map(F,sys.argv[1:]))
