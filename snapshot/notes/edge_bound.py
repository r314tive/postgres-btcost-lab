"""Bounds for two censored ordered streams. Python 3.10+, no database."""
from collections import Counter, defaultdict
from fractions import Fraction as F
from itertools import product
from math import sqrt


def cell(mask, A, I):
    # A and I each contain bit masks (known positives, free positions).
    p, u = A
    q, v = I
    return tuple((mask & part).bit_count() for part in (
        p & q, u & ~(q | v), u & q, v & ~(p | u), v & p, u & v))


def joint(row, a, i):
    # a,i are counts of additional positive labels, not total counts.
    f, x0, x1, y0, y1, z = row
    assert 0 <= a <= x0+x1+z and 0 <= i <= y0+y1+z
    lo = f + max(0, max(0, a-x0) + max(0, i-y0) - z)
    pa, pi = min(a, x1), min(i, y1)
    hi = f + pa + pi + min(z, a-pa, i-pi)
    return lo, hi


def page_dp(rows):
    # For every possible pair of quotas, minimize/maximize occupied AND pages.
    states = {(0, 0): (0, 0)}
    for row in rows:
        nxt = {}
        _, x0, x1, y0, y1, z = row
        for a in range(x0+x1+z+1):
            for i in range(y0+y1+z+1):
                lo, hi = joint(row, a, i)
                for (p, q), (l, h) in states.items():
                    key = p+a, q+i
                    v, w = nxt.get(key, (len(rows)+1, -1))
                    nxt[key] = min(v, l+(lo > 0)), max(w, h+(hi > 0))
        states = nxt
    return states


def exhaustive():
    tested = 0
    for n in range(1, 5):
        all_rows = (1 << n)-1
        blocks = [(3 << b) & all_rows for b in range(0, n, 2)]
        choices = {}
        for flags in product(range(3), repeat=n):
            pos = sum(1 << j for j,v in enumerate(flags) if v == 1)
            free = sum(1 << j for j,v in enumerate(flags) if v == 2)
            choices[pos, free] = [(u.bit_count(), pos | u) for u in range(1 << n)
                                  if not (u & ~free)]
        for A, I in product(choices, repeat=2):
            row = cell(all_rows, A, I)
            page = page_dp([cell(b, A, I) for b in blocks])
            js, hs = defaultdict(set), defaultdict(set)
            for a, X in choices[A]:
                for i, Y in choices[I]:
                    js[a,i].add((X & Y).bit_count())
                    hs[a,i].add(sum(bool(X & Y & b) for b in blocks))
            assert page.keys() == hs.keys()
            for quotas in js:
                lo, hi = joint(row, *quotas)
                l, h = page[quotas]
                assert js[quotas] == set(range(lo, hi+1))
                assert hs[quotas] == set(range(l, h+1))
                tested += 1
    print('exhaustive intervals', tested)


def occupancy(fixed, free, target, extra):
    """Known target. A pages use all slots, AND pages use I slots."""
    known = {p for p, _ in fixed & target}
    caps = Counter(p for p, _ in free & target if p not in known)
    remaining = extra - (len(free)-sum(caps.values()))
    lo = len(known)
    for count in sorted(caps.values(), reverse=True):
        if remaining <= 0:
            break
        remaining -= count
        lo += 1
    assert remaining <= 0
    return lo, len(known)+min(extra,len(caps))


def minimax(x, y, common, minimum=14):
    # Compare f=A and g=AND under exact fixed index costs.
    assert y > 4 and x + 1574 > x + y
    l = F(x+y+common, x+minimum)
    r = F(x+1574, x+y)
    mix = (l-1)/(l+r-2)
    value = mix + (1-mix)*l
    assert value == mix*r + 1-mix
    print('AND worst',l,'A worst',r,'pure',min(l,r),
          'P(A)',mix,'mixed',value,float(value))


def example(x=11, y=177):
    # Local page numbers in the append. Old 20 pages shift all numbers by 20.
    rows = [(p,s) for p in range(1588) for s in range(1,158)]
    I = {(p,s) for p,s in rows if 2 <= p <= 13 or 1584 <= p <= 1585
         or (14 <= p <= 1583 and s <= 27)}
    edge = {(p,s) for p,s in rows if p <= 1 or p >= 1586}
    left = edge | {(p,s) for p,s in rows if 4 <= p <= 13}
    right = edge | {(p,s) for p,s in rows if 14 <= p <= 1583 and s == 157}
    zero = edge | {(p,s) for p,s in rows if (14 <= p <= 25 and s > 27)
                   or (p == 26 and 28 <= s <= 37)}
    # L' moves page 1586 to page 2, keeping the real first and last leaf output.
    third = {(p,s) for p,s in left if p != 1586} | {(2,s) for s in range(1,158)}
    front = {(p,s) for p,s in rows if p < 14}
    assert len(I) == 44588 and len(left) == len(right) == len(third) == 2198
    assert (2198 % 261, 44588 % 261) == (110, 218)
    def pages(s):
        return len({p for p,_ in s})
    assert pages(I) == 1584
    for A, expected in ((left,(1570,14,10)),(right,(0,1574,0)),(third,(1727,14,11)),
                        (front,(1884,14,12)),(zero,(0,17,0))):
        assert len(A) == 2198
        stats = len(A & I), pages(A), pages(A & I)
        assert stats == expected
        print('J,HA,HAND',stats,'model A,AND',x+stats[1],x+y+stats[2])
    for first, last, expected in ((261,0,(1937,(14,1588),(0,1584))),
                                  (261,110,(1827,(14,1588),(0,1584))),
                                  (314,314,(1570,(14,1574),(0,1570)))):
        a = sorted(left)
        stop = len(a)-last
        for A in [right, zero, {0:front,110:third,314:left}[last]]:
            assert sorted(A)[:first] == a[:first] and sorted(A)[stop:] == a[stop:]
        fixed = set(a[:first]+a[stop:])
        free = {t for t in rows if a[first-1] < t and (not last or t < a[stop])}
        extra = len(a)-len(fixed)
        possible = len(free & I)
        assert not fixed & I
        assert max(0, extra-(len(free)-possible)) == 0
        stats = (min(extra,possible),occupancy(fixed,free,set(rows),extra),
                 occupancy(fixed,free,I,extra))
        assert stats == expected, stats
        print('edges',first,last,'Jmax and page intervals',stats)
        minimax(x,y,{0:12,110:11,314:10}[last])
        if first == last == 314:
            assert occupancy(fixed,free-I,set(rows),extra) == (17,1574)
    assert Counter((t in zero,t in I) for t in rows) == Counter((t in right,t in I) for t in rows)
    print('known J=0')
    minimax(x,y,0,17)
    # Keep one identical matching TID, avoiding a known empty SQL result.
    sparse = (right - {(14,157)}) | {(14,1)}
    dense = (zero - {(26,37)}) | {(14,1)}
    assert sparse & I == dense & I == {(14,1)}
    assert (pages(dense), pages(sparse)) == (17,1574)
    assert sorted(sparse)[:314] == sorted(dense)[:314]
    assert sorted(sparse)[-314:] == sorted(dense)[-314:]
    assert Counter((t in sparse,t in I) for t in rows) == Counter((t in dense,t in I) for t in rows)
    print('known J=1')
    minimax(x,y+1,0,17)
    print('shifted J minimax',sqrt(1571)-1,sqrt(1571))


if __name__ == '__main__':
    exhaustive()
    example()
