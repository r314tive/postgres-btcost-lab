"""Paired estimates on the six complete Workbench epochs."""
from functools import lru_cache
from itertools import combinations_with_replacement
from math import factorial, fsum, prod

import study
from evidence import require

N = study.EPOCHS
DRAWS = N**N
TAIL = DRAWS//40


def mean(values):
    seq = tuple(values)
    return fsum(seq)/len(seq)


def weights():
    # Keep one representative for each set of draw counts.
    for sample in combinations_with_replacement(range(N), N):
        counts = tuple(sample.count(i) for i in range(N))
        yield counts, factorial(N)//prod(factorial(k) for k in counts)


WEIGHTS = tuple(weights())
require(sum(w for _,w in WEIGHTS)==DRAWS, "bootstrap size")


def average(draw, values):
    return fsum(c*v for c,v in zip(draw,values))/N


def quantiles(dist):
    cumulative = 0
    low = None
    for value, count in sorted(dist):
        cumulative += count
        if cumulative > TAIL and low is None:
            low = value
        if cumulative >= DRAWS-TAIL:
            return low,value
    raise ValueError("incomplete distribution")


@lru_cache(maxsize=256)
def denominators(base):
    require(len(base)==N and min(base)>0, "denominator")
    return tuple(average(draw,base) for draw,_ in WEIGHTS)


def interval(values, base=None):
    """Point, lower and upper. If base is given, compute percentages."""
    require(len(values)==N, "expected six epochs")
    point = mean(values)
    dist = [(average(d,values),w) for d,w in WEIGHTS]
    if base is not None:
        point = 100*point/mean(base)
        dist = [(100*d/x,w) for (d,w),x in zip(dist,denominators(tuple(base)))]
    return point,*quantiles(dist)


def columns(name, values, base=None):
    x,lo,hi = interval(values,base)
    return {name:x, name+"_lo":lo, name+"_hi":hi}


def subtract(a,b):
    require(len(a)==len(b), "mismatched observations")
    return tuple(x-y for x,y in zip(a,b))


def paired(a,b,name="saved"):
    delta = subtract(a,b)
    return dict(base_us=mean(a), alternative_us=mean(b),
                **columns(name,delta), **columns("pct",delta,a))


def leave_one_out(values):
    kept = [mean(values[:i]+values[i+1:]) for i in range(len(values))]
    return min(kept),max(kept)


def decision(effect, percentage, lower, upper):
    if effect > 0 and percentage >= 1 and lower > 0:
        return "packed"
    if effect < 0 and percentage <= -1 and upper < 0:
        return "even"
    return "open"
