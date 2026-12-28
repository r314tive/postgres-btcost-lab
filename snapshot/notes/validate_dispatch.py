"""Recompute all cross-build comparisons of the inline transfer and guarded probes."""
from collections import Counter
if __package__:
    from . import dispatch as d, freshkeys as f, routing as r
else:
    import dispatch as d, freshkeys as f, routing as r
def fresh():
    rows=list(f.skew.cases(f.NAMES,f.PREFIX,f.jobs,f.render))
    n=diff=0
    for tag,x,z in rows:
        plans=x['plans']
        for k,q in plans['plainmix'].items():
            assert q['Plan']['Total Cost']==plans['mixfast'][k]['Plan']['Total Cost'],(tag,k)
            n+=1
        for k,q in z.items():
            assert all(y['match'] for y in q.values())
            assert len({min(y['forced'].values()) for y in q.values()})==1
            diff+=int(len({tuple(sorted(y['forced'].items())) for y in q.values()})>1)
    print('equal total costs',n,'differing controls, identical minima',diff)
    for mode in ('generic','custom'):
        obs=[(tag,k,q) for tag,x,z in rows if x['params']['mode']==mode for k,q in z.items()]
        for v in f.NAMES:
            signs=Counter((q[v]['b']>q['base']['b'])-(q[v]['b']<q['base']['b']) for tag,k,q in obs)
            print(mode,v,len(obs),sum(q[v]['b'] for _,_,q in obs),max((q[v]['regret'],tag,k) for tag,k,q in obs),[signs[i] for i in (-1,0,1)])
        for tag,k,q in obs:
            if tag.startswith('s03') and k.startswith('prefix'):
                print(tag,k,*(q[v]['b'] for v in f.NAMES))
def check():
    xs=list(d.cases())
    assert len(xs)==12
    for tag,x,z in xs:
        for k,q in z['base'].items():
            assert q['split']['b']==q['custom']['b']
        for v in d.NAMES:
            for k,q in z[v].items():
                assert (q['split']['best']==0)==(k=='null')
                assert len(q['split']['path'])==int(k!='null')
                if k=='null':assert q['guard']['b']==0
    print('base split and custom B identical',sum(len(z['base']) for tag,x,z in xs))
    for mode in ('fresh','stale'):
        ys=[q for tag,x,z in r.cases() if x['params']['mode']==mode for q in z['base'].values()]
        for a in r.ACTIONS[:6]:
            print(mode,a,len(ys),sum(q[a]['b'] for q in ys),max(q[a]['r'] for q in ys))
if __name__=='__main__':fresh();check()
