"""Exhaustive completions of two partially observed binary columns."""
from collections import Counter, defaultdict
from itertools import product
from math import sqrt


def bounds(N, nA, nB, p, q, x, y, z):
    u = N - p - q
    a = nA - p
    b = nB - x - y - z
    assert 0 <= a <= u and 0 <= b <= N - x - y - z
    lo = x + max(0, a - (u - z))
    hi = x + min(a, z)
    return max(lo, nA + nB - N), min(nA, hi + b)


def exhaustive(N):
    # A has three labels: unknown (0), fixed true (1), fixed false (2).
    # B has only known true (1) and unknown (0).
    count = 0
    universe = (1 << N) - 1
    for marks in product(range(3), repeat=N):
        P = sum(1 << i for i,v in enumerate(marks) if v == 1)
        Q = sum(1 << i for i,v in enumerate(marks) if v == 2)
        U = universe ^ (P | Q)
        As = [a for a in range(1 << N) if a & P == P and not a & Q]
        for S in range(1 << N):
            Bs = [b for b in range(1 << N) if b & S == S]
            observed = defaultdict(set)
            samples = Counter()
            totals = Counter()
            for a in As:
                for b in Bs:
                    key = (a.bit_count(), b.bit_count())
                    joint = (a & b).bit_count()
                    observed[key].add(joint)
                    totals[key] += joint
                    samples[key] += 1
            inputs = tuple(m.bit_count() for m in (P,Q,P&S,Q&S,U&S))
            for (na,nb), actual in observed.items():
                lo, hi = bounds(N,na,nb,*inputs)
                assert actual == set(range(lo,hi+1)), (N,na,nb,inputs,actual)
                # Conditional expectation for uniform completions, no rounding.
                p,q,x,y,z = inputs
                u = max(1, N-p-q)
                v = max(1, N-x-y-z)
                ut = x*u+(na-p)*z
                numerator = ut*v+(nb-x-y-z)*(na*u-ut)
                assert totals[na,nb]*u*v == samples[na,nb]*numerator
                count += 1
    return count


if __name__ == '__main__':
    print('intervals', sum(exhaustive(n) for n in range(1,7)))
    for m in range(1,20001):
        lo, hi = bounds(100000,75000,80000,1000,0,0,0,m)
        assert (lo,hi) == (55000,75000)
    print(lo,hi,sqrt(lo*hi),sqrt(hi/lo),60000/1001)
