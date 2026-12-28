"""Counts on forced siblings for phase_jump.py. No server, stdlib only.

py -B work/next/notes/stride_bound.py
Add --rows to print each measured key, --grid to print all mean phase results.
"""
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys
from typing import NamedTuple


class Count(NamedTuple):
    x: int = 0  # line val == z
    a: int = 0  # anchors with a prefix extraction
    p: int = 0  # prefix comparisons at far endpoints
    y: int = 0  # far id equalities
    e: int = 0  # far equalities that returned true
    d: int = 0  # failed initial probe (no safe advance)

    @property
    def w(self):
        return self.x + self.p + 3*self.y - 2*self.e


def direct(page, z, s=32):
    """Literal counter model of CHECK on one page, no special tuples."""
    n = len(page)
    i = gate = x = a = p = y = e = d = 0
    while i < n:
        t, v = page[i]
        x += 1
        safe = i
        if v != z and i >= gate and i+s <= n:
            a += 1
            gate = i+s
            span = s
            while True:
                j = min(i+span, n)-1
                u, w = page[j]
                p += 1
                if u != t:
                    break
                y += 1
                e += w == z
                if w == z or (w < z) != (v < z):
                    break
                safe = j
                if j == n-1:
                    break
                span *= 2
            d += safe == i
        i = safe+1
    assert a <= n//s and p <= 2*(n//s) and y <= p
    return Count(x, a, p, y, e, d)


def closed(L, G, r, phi, s=32):
    """Constant G and absent z. Jump in one step over a dyadic safe span."""
    assert 0 <= r <= G and 0 <= phi < G
    i = x = a = p = y = d = 0
    while i+s <= L:
        a += 1
        pos = (i+phi) % G
        end = i+G-pos
        limit = i+r-pos if pos < r else end
        clean = (limit-i)//s
        if clean == 0:
            x += s
            d += 1
            p += 1
            y += i+s <= end
            i += s
        elif limit >= L:
            b = 1+((L-i-1)//s).bit_length()
            x += 1
            p += b
            y += b
            i = L
        else:
            b = clean.bit_length()
            x += 1
            p += b+1
            y += b + (min(i+(s << b), L) <= end)
            i += s << (b-1)
    return Count(x+L-i, a, p, y, 0, d)


@lru_cache(maxsize=None)
def partition(L, delta):
    """Minimize the worst-case certificate bound, excluding the gate."""
    m = 2*delta+1
    best = (L, 0)
    for k in range(m+1, L//5+1):
        a, b = divmod(L, k)
        best = min(best, (5*k+m*a+min(m, b)-5*delta-1, k))
    return best


def robust(page, z):
    """Balanced cells, conditional on regular non-NULL unique pairs."""
    L = len(page)
    bound, k = partition(L, abs(page[-1][0]-page[0][0]))
    if k == 0:
        return L, bound
    w = 0
    for j in range(k):
        lo, hi = j*L//k, (j+1)*L//k
        t, v = page[lo]
        u, y = page[hi-1]
        if v == z:
            w += hi-lo
        elif t != u:
            w += hi-lo+1
        elif y == z or (y < z) != (v < z):
            w += hi-lo+4-2*(y == z)
        else:
            w += 5
    assert w <= bound <= L
    return w, bound


def witness(L, G, a_cost=1, b_cost=3, s=32):
    """Worst-phase search. Discard provable winners using dirty windows."""
    q = L//s
    if G <= s:
        return 0, G//2
    n = (L-2)//G+1
    gain = s-1-2*(a_cost+b_cost)
    assert gain > 0
    if gain*(q-2*n) > (2*a_cost+b_cost)*n:
        return None
    masks = [sum(1 << (i//s) for i in range(a, q*s, G) if i % s)
             for a in range(G)]
    for a, ta in enumerate(masks):
        for b, tb in enumerate(masks):
            d = (ta | tb).bit_count()
            loss = a_cost*d+b_cost*(d-ta.bit_count())
            if gain*(q-d) <= loss:
                phi, r = -a % G, (b-a) % G
                c = closed(L, G, r, phi, s)
                w = c.x+a_cost*c.p+b_cost*c.y
                assert c.d == d and w <= L-gain*(q-d)+loss
                if w >= L:
                    return phi, r
    return None


def thresholds():
    for L, cut in ((261, (74, 74, 74)), (1051, (66, 68, 72))):
        for (a, b), last in zip(((0, 1), (1, 1), (1, 3)), cut):
            for G in range(1, 257):
                w = witness(L, G, a, b)
                assert (w is None) == (G > last)
                if w:
                    phi, r = w
                    c = closed(L, G, r, phi)
                    assert c.x+a*c.p+b*c.y >= L
            print('uniform', L, a, b, 'first guaranteed', last+1)
        cut16 = (34, 36, 46) if L == 261 else (32, 36, 44)
        for (a, b), last in zip(((0, 1), (1, 1), (1, 3)), cut16):
            bad = [g for g in range(1, 257) if witness(L, g, a, b, 16)]
            expected = list(range(1, last+1))
            if L == 1051 and b == 3:
                expected.remove(43)
            assert bad == expected
            print('uniform s=16', L, a, b, 'last failure', max(bad))
        # One arbitrary split per tenant. A cell entirely in tenant t
        # can fail from a split at most once per t, even at the edges.
        start = 75 if L == 261 else 74
        for G in range(start, 257):
            for phi in range(G):
                owners = [i//G for i in range(phi, phi+L-31, 32)
                          if i % G + 32 <= G]
                dt = L//32-len(owners)
                dc = len(set(owners))
                assert dt+4*dc < 23*(len(owners)-dc)
        print('arbitrary W', L, 'first guaranteed', start)
    # This one extra case separates common from arbitrary rank.
    R = [40, 31, 22, 13, 36, 27, 18, 41, 32, 23, 14, 37, 28, 19, 10]
    page = [(t, p-R[t]) for t, p in (divmod(i+39, 73) for i in range(1051))]
    c = direct(page, -0.5)
    assert c == Count(958, 32, 35, 21, 0, 29) and c.w == 1056
    for L in (261, 1051):
        print('gate', L, max(d for d in range(L) if partition(L, d)[1]))


def grids():
    checked = 0
    for L in (261, 1051):
        for G in range(1, 257):
            for r in sorted({0, G//2}):
                total = [0]*7
                for phi in range(G):
                    c = closed(L, G, r, phi)
                    for j, v in enumerate((*c, c.w)):
                        total[j] += v
                    if phi in (0, G//2, G-1):
                        page = [divmod(i+phi, G) for i in range(L)]
                        assert direct(page, r-0.5) == c
                        robust(page, r-0.5)
                        robust(page, r)
                        checked += 1
                good = max(0, r-31)+max(0, G-r-31)
                assert total[5] == (L//32)*(G-good)
                if '--grid' in sys.argv:
                    print('grid', L, G, r, *[round(t/G, 3) for t in total])
    print('grid cross-checks', checked)


def forced(G, K, L, z):
    """Replay the original primitive searches on the generated order.

    Positions t*G+i contain (t,i*K+t). Omit the rightmost leaf and model
    the boundary high key as truncated exactly at tenant transitions.
    """
    Q = (K*G-2)//L
    g, mode = -1, 'seek'
    for j in range(Q):
        u, v = divmod((j+1)*L, G)
        y = v*K+u if v else None
        before = u < g or (u == g and (y is None or y < z))
        if mode == 'seek' and (before or (u == g and y == z)):
            continue
        if mode == 'check' and before:
            mode = 'seek'
            continue
        first = mode == 'seek'
        advances = 0
        if not first:
            yield j
        elif y is not None and y != z:
            for i in range(j*L, (j+1)*L+1):
                t, r = divmod(i, G)
                val = r*K+t
                if t > g or (t == g and val > z):
                    advances += 1
                    g = t+(val > z)
        g = u+int(y is not None and y > z)
        if y == z:
            mode = 'open'
        elif not first or y is None or advances > 3:
            mode = 'check'
        else:
            mode = 'seek'


def key(G, K, L, z):
    total = [0]*6
    f = w = bound = 0
    for j in forced(G, K, L, z):
        start = j*L
        page = [(t, r*K+t) for t, r in
                (divmod(i, G) for i in range(start, start+L))]
        c = direct(page, z)
        if start//G > z % K:
            assert c == closed(L, G, z//K, start % G)
        for h, n in enumerate(c):
            total[h] += n
        f += L
        v, b = robust(page, z)
        w += v
        bound += b
    c = Count(*total)
    return (f, *c, c.w, w, bound)


def archives():
    root = Path(__file__).resolve().parents[1]/'evidence'
    rows = []
    for path in sorted(root.glob('stride_plan-stride-b*-g*.json.gz')):
        with gzip.open(path) as f:
            data = json.load(f)
        q = data['params']
        G, K, L = q['per'], q['actual'], q['L']
        if G > 256:
            continue
        ys = {}
        for j, offset in enumerate(q['offsets']):
            z = j+offset
            ys[j+1] = key(G, K, L, z)
            rows.append((L, G, j+1, *ys[j+1]))
        queried = set()
        for part in data['parts']:
            v = part['v']
            if v not in ('btmeter', 'btfirstmeter'):
                continue
            for (arm, k, i, m), doc in zip(data['labels'], part['plans']):
                if arm != 'i' or i < 0 or m != 1:
                    continue
                actual = doc['Plan']
                f, x, a, p, y, e, d, w, alt, b = ys[k]
                if v == 'btmeter':
                    assert actual[17] == f, (path, k, f, actual)
                else:
                    assert actual[3:5] == [x, y], (path, k, x, y, actual)
                queried.add((v, k, i))
        assert len(queried) == 2*8*q['reps']
    print('measured keys', len(rows))
    print('L G [k] F X A P Y E D W Wpartition bound')
    for L, G in sorted({r[:2] for r in rows}):
        rr = [r for r in rows if r[:2] == (L, G)]
        if '--rows' in sys.argv:
            for r in rr:
                print(*r)
        print(L, G, *[sum(col) for col in list(zip(*rr))[3:]])
    for L in (261, 1051, None):
        rr = [r for r in rows if L is None or r[0] == L]
        if rr:
            print('total', L or 'both', sum(r[3]//r[0] for r in rr), 'pages', *[sum(col) for col in list(zip(*rr))[3:]])


if __name__ == '__main__':
    grids()
    thresholds()
    archives()
