"""Per-history loss, equal data across reruns and controls under changing argument frequencies."""
if __package__:
    from . import cache_all as a
else:
    import cache_all as a
def signature(rows):return [(r['chosen'],r['path'],r['cost'],r['b']) for r in rows]
def B(g,v,k,mode='auto'):return sum(r['b'] for r in g[v,mode,k])
def audit():
    prior={tag:g for tag,x,g in a.r.cases()}
    xs=list(a.cases())
    assert len(prior)==12 and len(xs)==18
    match=0
    worse=[]
    for tag,x,g in xs:
        if tag in prior:
            for v in ('base','mixfast','riskpage'):
                for m in a.c.MODES:
                    for k in a.r.STARTS:
                        assert signature(prior[tag][v,m,k])==signature(g[v,m,k]),(tag,v,m,k)
                        match+=25
        for k in a.r.STARTS:
            if B(g,'riskall',k)>B(g,'base',k):worse.append((tag[:3],k))
        if tag[:3] in ('s03','s24','s25'):
            for v in a.NAMES:
                print(tag[:3],v,[(k,B(g,v,k),g[v,'auto',k][-1]['generic'],g[v,'auto',k][-1]['path']) for k in ('lead5','last5','hot')])
    for k in a.r.STARTS:
        print(k,*(sum(B(g,v,k) for tag,x,g in xs) for v in a.NAMES))
    print('same results across reruns',match,'worse',worse)
if __name__=='__main__':audit()
