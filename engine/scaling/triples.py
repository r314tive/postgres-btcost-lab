"""Explore the earlier median on each choice of three complete epochs."""
from itertools import combinations
from statistics import median

import study
from contrasts import TARGET
from estimate import mean,N


def reduced(cell,epochs,arm):
    def elapsed(build,mode):
        def middle(case):
            values = cell.series(build,mode,arm,case=case)
            return median(values[2*e+r] for e in epochs for r in (0,1))
        return mean(middle(c) for c in study.CASES)
    base,build = TARGET
    def saved(mode):
        return elapsed(base,mode)-elapsed(build,mode)
    even,packed = saved("even"),saved("packed")
    return even,packed,packed-even


def run(cells):
    for (profile,policy,n,_),cell in cells.items():
        if n!=4 or profile=="startup":
            continue
        for seq in combinations(range(N),3):
            for arm in ("B","A","B-A"):
                even,packed,d = reduced(cell,seq,arm)
                yield dict(profile=profile,policy=policy,epochs="-".join(str(e+1) for e in seq),
                           arm=arm,even=even,packed=packed,d=d)
