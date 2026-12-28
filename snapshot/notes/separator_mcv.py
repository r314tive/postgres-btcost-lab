"""Only reads existing lab archives. No PostgreSQL or network.
From work/next run python -B notes/separator_mcv.py.
"""
from bisect import bisect_left
from collections import Counter, defaultdict
import gzip
from itertools import accumulate
import json
from pathlib import Path
from struct import pack, unpack

E = Path(__file__).resolve().parents[1] / 'evidence'


def f4(x):
    return unpack('!f', pack('!f', x))[0]


def rows(n, k, singleton=None, swap=False):
    data = [(j % k, j+1) for j in range(n - (singleton is not None))]
    if singleton is not None:
        data.append((singleton, n))
    if swap:
        assert data[32725] == (86, 32726)
        data[32725] = (117, 32726)
    return sorted(data)


def cuts(counts, L):
    limit = sum(counts) - 2
    return [b // L for b in accumulate(counts) if b % L == 0 and b <= limit]


def walk(data, L, z):
    """Specialization of phase-review.md to distinct int pairs, equal
    packing L except rightmost. Tenants contiguous. First search MINVAL.
    z is the query id in generator coordinates. Returns S,V,F,B.
    """
    t, mode = -10**12, 'seek'
    S = V = F = 0
    last = (len(data)-2) // L
    while True:
        first = mode == 'seek'
        if first:
            S += 1
            x = bisect_left(data, (t,z))
            p = min(last, x // L)
            if (0 < x < len(data) and x % L == 0 and
                    data[x][0] == data[x-1][0] and data[x] > (t,z)):
                p -= 1
        else:
            p += 1
            x = p * L
        V += 1
        assert V < 3*last+10
        if p == last:
            return S, V, F, S+V+1

        end = (p+1)*L
        h, w = data[end]
        cut = data[end-1][0] != h
        if mode == 'behind' and (h < t or (h == t and (cut or w < z))):
            mode = 'seek'
            continue
        if not first:
            F += L
            x, t = end, -10**12
        advances = 0
        while True:
            g, u = data[x]
            if x == end and (g < t or (g == t and (cut or u <= z))):
                mode = 'next'
                break
            if g < t or (g == t and u <= z):
                x += 1
                continue
            advances += 1
            t = g + int(u > z and not (x == end and cut))
            retry = 'behind' if not first or advances > 3 else 'seek'
            if x == end:
                mode = 'behind' if cut else 'next' if u == z else retry
                break
            if u != z:
                if h < t or (h == t and not cut and w < z):
                    mode = retry
                    break
                if h == t and cut:
                    mode = 'behind'
                    break
            x += 1


def split_examples():
    # Arithmetic collision only. Much larger than standard ANALYZE samples.
    assert [f4((2**25+j) / 2**26) for j in (-1,0,1)] == [0.5]*3
    for ff in [90,89]:
        L = (8192-24-16-4-8192*(100-ff)//100)//28
        print('fillfactor', ff, L, walk(rows(5160,20), L, 1))
    for singleton in (127,-1):
        data = rows(32756,127,singleton)
        print('singleton', singleton+1, walk(data,261,32520))
    for change in (False,True):
        data = rows(1392,4)
        if change:
            data.sort(key=lambda t:t[1])
            data[1032] = (0,1048)
            data[1047] = (3,1033)
            data.sort()
        assert Counter(g for g,i in data)==Counter({g:348 for g in range(4)})
        assert sorted(i for g,i in data)==list(range(1,1393))
        assert (0,1045) in data
        print('same marginal', change, data[261::261], walk(data,261,1045))


def archived():
    for suite in ['cacheflip_pivot', 'tid_only', 'cacheflip_test']:
        coverage, errors = Counter(), []
        for f in sorted(E.glob(suite+'-*.json.gz')):
            with gzip.open(f) as stream:
                x = json.load(stream)
            q = x['params']
            n, L, K = q['n'], q['L'], q['actual']
            M = x['physical'][-1]['relpages'] - 2
            assert M == 1 + (n-2) // L
            regular = K - q['extra']
            data = rows(n, regular, regular if q['extra'] else None, q.get('swap'))
            sizes = list(Counter(t for t,u in data).values())
            assert len(sizes) == K
            if 'groups' in x['aux']:
                assert sizes == x['aux']['groups']
                actual_cuts = [i for i,l in enumerate(x['aux']['leaves']) if i>0 and l[1]==0]
                assert actual_cuts == cuts(sizes,L)

            stat = next(s for s in x['stats'] if s['attname']=='tenant_id')
            assert stat['n_distinct']==K and stat['null_frac']==0
            freq=[f4(x) for x in stat['most_common_freqs']]
            counts=[round(n*w) for w in freq]
            # Slots store values in parallel; the archives only retain the numbers.
            assert counts == sorted(sizes,reverse=True)[:len(counts)]
            assert all(f4(u/n)==w for u,w in zip(counts,freq))
            errors.extend(abs(u-n*w) for u,w in zip(counts,freq))
            full = len(counts)==K and sum(counts)==n
            coverage['full' if full else 'one' if sum(counts)==n-1 else 'other'] += 1
            near = regular==M+1 and max(sizes)<=L and min(sizes[:regular])>L/2
            if near:
                coverage['near']+=1
                coverage['near_full']+=full
            if near and not full:
                assert sum(counts) == n-1 and sizes[-1] == 1
                before,after = (next(iter(cuts(g,L)),M) for g in ([1]+sizes[:-1],sizes))
                coverage['singleton_stable'] += int(before==after)
                print('singleton either side',q['tag'],before,after)
            if full and cuts(counts,L)!=cuts(sizes,L):
                coverage['misordered']+=1

            truths=defaultdict(set)
            meter=defaultdict(set)
            for part in x['parts']:
                for label,doc in zip(x['labels'],part['plans'],strict=True):
                    if suite=='cacheflip_pivot':
                        arm,key,rep,is_meter=label
                        if arm!='i' or rep<0: continue
                        if is_meter and part['v']=='btmeter':
                            raw=doc['Plan']
                            meter[key].add((raw[5],raw[17]))
                        if is_meter or part['v']!='base':continue
                    else:
                        kind,*rest=label
                        if part['v']!='base' or kind!=('forced' if suite=='tid_only' else 'custom'):continue
                        arm,key,rep=rest
                        if arm!='i' or rep<0: continue
                    plan=doc['Plan']
                    assert plan['Shared Read Blocks']==0 and plan['Actual Rows']==1
                    truths[key].add((plan['Index Searches'],plan['Shared Hit Blocks']))
            assert len(truths)==8
            for key,vals in truths.items():
                assert len(vals)==1
                s,b=next(iter(vals))
                z=q['offsets'][key-1]+key
                result=walk(data,L,z)
                coverage['detailed']+=int((result[0],result[3])==(s,b))
                if meter:
                    assert meter[key]=={result[1:3]},(key,meter[key],result)
                first = next(iter(cuts(sizes,L)),M)
                ok = (s,b)==(first,first+M+1)
                coverage['observed']+=1
                coverage['narrow_ok' if near else 'far_ok']+=int(ok)
                coverage['narrow_n' if near else 'far_n']+=1
                if full:
                    coverage['covered_ok']+=int(ok)
                    coverage['covered_n']+=1
            print(q['tag'],n,len(counts),K,n-sum(counts),cuts(sizes,L)[:3],
                  'S/B at k8',truths[8],meter.get(8))
        assert coverage['detailed']==coverage['observed']
        assert coverage['narrow_ok']==coverage['narrow_n']
        print(suite,dict(coverage),'max count error',max(errors))


def check_phase():
    if __package__:
        from . import phase_path
    else:
        import phase_path
    checked=0
    for tag,x,z,logs in phase_path.cases():
        q=x['params']
        data=rows(q['n'],q['k'])
        for key,r in enumerate(q['ranks'],1):
            obs=z['btmeter','i',key][0]
            assert walk(data,q['L'],1+r*q['k'])==tuple(obs[j]for j in ('search','pages','forced2','b'))
            checked+=1
    print('phase checks',checked)


if __name__=='__main__':
    archived()
    check_phase()
    split_examples()
