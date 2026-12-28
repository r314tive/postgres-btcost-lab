"""Reconstruct ordered TID blocks in pivot_transfer, without PostgreSQL."""
from collections import Counter, defaultdict
from functools import lru_cache
from math import comb, sqrt
from fractions import Fraction
from pathlib import Path
import gzip
import json

RAW = Path(__file__).resolve().parents[1] / 'evidence'


def hashint8(x):
    # For fixture inputs in [0, 2**31), src/common/hashfn.c:610-622.
    assert 0 <= x < (1 << 31)
    mask = (1 << 32) - 1
    def step(v, y, shift):
        return ((v ^ y) - ((y << shift) | (y >> (32-shift)))) & mask
    b = c = 0x9e3779b9 + 4 + 3923095
    a = (b+x) & mask
    c = step(c, b, 14)
    a = step(a, c, 11)
    b = step(b, a, 25)
    c = step(c, b, 16)
    a = step(a, c, 4)
    b = step(b, a, 14)
    c = step(c, b, 24)
    return c if c < (1 << 31) else c - (1 << 32)


@lru_cache(maxsize=8)
def order(size, scatter):
    rows = range(1, size+1)
    return sorted(rows, key=lambda i: hashint8(i+853)) if scatter else rows


def streams(p):
    m, n, j, k = (p[f] for f in ('m', 'n', 'j', 'k'))
    width = ((24 + 8 + 4 + p['width'] + 2 + 7) // 8)*8 + 4
    per = (p['block']*1024-24)//width
    A, I = [], defaultdict(list)
    size = 2*m+n-j
    for pos, i in enumerate(order(size, p['scatter']), 8192):
        if p['skew'] == 'hide':
            tenant = 2+i % (k-1)
        elif p['skew'] == 'skew':
            tenant = 1 if i % 3 == 0 else 2+i % (k-1)
        else:
            tenant = 1+i % k
        if i <= m or (i > 2*m-j and p['world'] == 'L'):
            A.append(pos//per)
        if i <= j or m < i <= 2*m-j or (i > 2*m-j and p['world'] == 'R'):
            I[tenant].append(pos//per)
    return {1: A}, dict(I)


def runs(blocks):
    return sum(i == 0 or p != blocks[i-1] for i, p in enumerate(blocks))


def read(tag):
    return json.loads(gzip.decompress((RAW / (tag+'.json.gz')).read_bytes()))


def data(x, variant, label='Q'):
    part = next(p for p in x['parts'] if p['v'] == variant)
    plans = {}
    for i, (mem, arm, key, rep, _) in enumerate(x['labels']):
        if key == label and rep == 1 and mem == 16384:
            plans[arm] = part['plans'][i]['Plan']
            if arm == 'native':
                logs = part['diag'][i]
                trace = {int(v[7]): tuple(float(y) for y in v[1:]) for v in logs if len(v)==14}
                joint = {tuple(float(y) for y in v[:5]) for v in logs if len(v)==6}
    return plans, trace, joint


def B(plan):
    return sum(plan[f'{kind} {op} Blocks'] for kind in ('Shared','Local') for op in ('Hit','Read'))


def audit():
    seen = 0
    singleton = 0
    for name in sorted(RAW.glob('pivot_transfer-*.json.gz')):
        x = json.loads(gzip.decompress(name.read_bytes()))
        p = x['params']
        tag = p['tag']
        plans, trace, _ = data(x, 'bmweight')
        # Rare id 1001 was inserted once, in tenant 2+1001%(k-1).
        if p['k'] > 1:
            rare, logs, _ = data(x, 'bmweight', 'rare')
            leaf, = rare['bi']['Plans']
            assert logs[1][:3] == (0, 0, 1)
            assert leaf['Actual Rows'] == 1
            assert B(rare['i']) == B(rare['bi']) == B(leaf)+1
            singleton += 1
        prev = None
        for series, variant in [('joint_test', 'bmjoint'), ('joint_cap', 'bmshrink')]:
            y = read(series+'-'+tag)
            assert x['stats'] == y['stats']
            _, other, joint = data(y, variant)
            assert trace == other and (prev is None or prev == joint)
            prev = joint
        for col, groups in enumerate(streams(p)):
            arm = 'ai'[col]
            bitmap = plans['b'+arm]
            leaf, = bitmap['Plans']
            blocks = [b for g in sorted(groups) for b in groups[g]]
            d = len(set(blocks))
            r = runs(blocks)
            first = groups.get(1, [])
            n, nr, end = map(int, trace[col][:3])
            assert len(first) >= n and runs(first[:n]) == nr, (tag, col, n, nr)
            if end:
                assert len(first) == n
            assert len(blocks) == leaf['Actual Rows']
            assert d == bitmap['Exact Heap Blocks']+bitmap['Lossy Heap Blocks']
            assert d+B(leaf) == B(bitmap)
            assert r+B(leaf) == B(plans[arm]), (tag, arm, r, B(leaf), B(plans[arm]))
            seen += 1
            print(tag, arm, 'D,K', p['k'], len(groups), 'probe', n, nr, end,
                  'T,R,H', len(blocks), r, d, 'index', B(leaf))
    assert seen == 32 and singleton == 10


def many_tenants():
    n = 157
    # Tenant 1 fills two pages. Then each tenant fills one page, or
    # all remaining tenants share the same 157 pages with one TID per page.
    packed = [0]*n+[1]*n+[2+i//n for i in range(n*n)]
    spread = [0]*n+[1]*n+list(range(2,2+n))*n
    assert packed[:261] == spread[:261]
    assert Counter(packed) == Counter(spread)
    assert len(set(packed)) == len(set(spread)) == n+2
    assert runs(packed) == n+2 and runs(spread) == n*n+2
    # Uniformly permute the n*n labels subject to n copies of each.
    C = n*n
    choose = {k: comb(k, n) for k in range(0,C+1,n)}
    top = 0
    for p in range(n):
        low, high = n*p, n*(n-p-1)
        for x in range(1,n+1):
            top += comb(n,x)*comb(low,n-x)*(comb(high+n-x,n)-choose[high])
    merge = Fraction(top, choose[C]*choose[C-n])
    distinct = n*(1-Fraction(choose[C-n],choose[C]))
    mean = 2+n*distinct-(n-1)*merge
    print('many: R,H', runs(packed),runs(spread),len(set(packed)),
          'mean R', float(mean), 'P(merge)',float(merge))
    print('many: minimax multiplicative',sqrt(runs(packed)*runs(spread)),
          sqrt(runs(spread)/runs(packed)))


def single(prefix, unobserved, same, per, pages):
    """Uniform equal capacity per later page, sample physical slots without replacement."""
    u = unobserved
    total = comb(same+per*pages, u)
    assert total > 0
    choose = [comb(same+per*j, u) for j in range(pages+1)]
    weights = {}
    for j in range(min(pages,u)+1):
        ways = sum((-1)**(j-i)*comb(j, i)*choose[i] for i in range(j+1))
        assert ways >= 0
        if ways:
            weights[prefix+j] = comb(pages,j)*ways
    assert sum(weights.values()) == total
    lower = prefix+max(0,(u-same+per-1)//per)
    upper = prefix+min(pages,u)
    assert (min(weights), max(weights)) == (lower, upper)
    mean = sum(Fraction(y*w,total) for y,w in weights.items())
    assert mean == prefix + pages*(1-Fraction(choose[pages-1], total))
    def quantile(p):
        c = 0
        for y, w in weights.items():
            c += w
            if c >= p*total:
                return y
    lo, hi = quantile(Fraction(1,40)), quantile(Fraction(39,40))
    covered = Fraction(sum(w for y,w in weights.items() if lo <= y <= hi),total)
    print('range',lower,upper,'mean',float(mean),'central',lo,hi,float(covered))
    print('minimax multiplicative',sqrt(lower*upper),sqrt(upper/lower))
    print('minimax additive',(lower+upper)/2,(upper-lower)/2)


def twins():
    common = list(range(261))
    packed = common+list(range(261,418))
    spread = common+[157*page for page in range(2,159)]
    assert packed[:261] == spread[:261]
    assert len(packed) == len(spread) == 418
    for hits, expected in ((packed,3),(spread,159)):
        assert hits == sorted(set(hits))
        pages = [i//157 for i in hits]
        assert runs(pages) == len(set(pages)) == expected
        assert runs(pages[:261]) == 2
    single(2,157,53,157,157)


if __name__ == '__main__':
    twins()
    many_tenants()
    audit()
