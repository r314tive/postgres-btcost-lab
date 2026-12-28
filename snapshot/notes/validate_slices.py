"""Reproduce the two main traces and bound checks, without a running backend."""
from collections import Counter
if __package__:
    from . import pager as p,page_transfer as fresh
else:
    import pager as p,page_transfer as fresh
def measure(xs,action):
    tallies=Counter()
    for side in (0,1):
        trace=[(turn[2]-turn[1],tag,k,turn) for tag,x,z,l in xs for k in l for turn in l[k][action] if turn[0]==side]
        print(action,'side',side,'max overshoot',max(trace))
    for tag,x,z,l in xs:
        for k in l:
            q=z[k]
            m=min(q['single'],q['alternate'])
            assert m==min(q['key'],q['id'])
            ts=l[k][action]
            excess=max([0]+[v[2]-v[1] for v in ts])
            cost=[sum(v[2] for v in ts if v[0]==side) for side in (0,1)]
            for j,name in enumerate(('single','alternate')):
                assert cost[j]<=q[name]
                if j==ts[-1][0]:assert cost[j]==q[name]
            assert q[action]==sum(cost)<=2*m+1+excess
            tallies.update({'n':1,'B':q[action],'min':m,'over 2':int(q[action]>2*m),'over 3':int(q[action]>3*m)})
    print(action,tallies)
def audit():
    old=list(p.s.cases())
    page=list(p.cases())
    new=list(fresh.cases())
    for xs,a in ((old,'unit'),(page,'unit'),(new,'priorunit'),(new,'unit')):
        measure(xs,a)
        for tag,x,z,l in xs:
            if tag in ('b8-w1000-k180-other','n5-b8-k540-h1'):
                print(tag,a,l['g7' if tag.startswith('b') else 'rare'][a])
if __name__=='__main__':audit()
