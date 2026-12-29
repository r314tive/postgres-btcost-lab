"""Check absolute positions of the arms, including the other three mixes."""
from collections import Counter
from itertools import product

import fixture as f


def positions(mode):
    # The reverse schedule repeats the same order within the cluster.
    slot = Counter()
    for e,r in product(range(6),range(len(f.study.CASES))):
        for i,(m,a,*_) in enumerate(f.design(e,r,4)):
            if m==mode:
                slot[f.ARMS[a],i] += 1
    return slot


def profile(slot):
    for arm in f.ARMS:
        counts = tuple(sum(slot[arm,j] for j in range(i,64,4)) for i in range(4))
        yield arm,*counts,slot[arm,0]


if __name__=="__main__":
    for m,name in enumerate(f.study.MODES):
        print(name)
        print("arm   1   2   3   4   at block 1")
        for a,*v,n in profile(positions(m)):
            print(f"{a:>3}",*(f"{x:3d}" for x in v),f"{n:8d}")
