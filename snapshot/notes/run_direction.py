"""Rebuild the stopping direction of a merge from independent heap CTIDs."""
if __package__:
    from . import run_new as r
else:
    import run_new as r
def check():
    count=0
    for tag,x,z in r.cases():
        p=x['params']
        if p['pair']!='b32-w444-k37-n10667-fresh':continue
        row=lambda v:z[v,64,'zero','native']
        traces=[row(v)['trace']for v in ('bmshrink','bmdual')]
        assert traces[0]==traces[1] and len(traces[0])==2
        n={l[7]:int(l[1])for l in traces[0]}
        t=x['aux']['tids']
        assert all(j==p['lead']for _,_,j,g,h in t if h==20)
        streams=r.streams(t,11,20)
        a,b=streams['a'][:n[0]],streams['i'][:n[1]]
        assert len(streams['a'])==len(streams['i'])==p['n']
        assert not set(streams['a'])&set(streams['i'])
        i=j=0
        while i<len(a) and j<len(b):
            if a[i]<b[j]:i+=1
            else:j+=1
        for v,horizon in [('bmshrink',i),('bmdual',j)]:
            q=row(v)
            assert bool(q['joint'])==bool(horizon)
            for u,w,c,sel,prior,result in q['joint']:
                assert (u,w,c)==(i,j,0) and prior==sel*sel and result==prior/(horizon+1)
        prices=tuple(row(v)['b']for v in ('bmshrink','bmdual'))
        assert prices==((21,728) if i else (1611,21))
        print(tag,a[0],a[-1],b[0],b[-1],i,j,prices)
        count+=1
    assert count==2
if __name__=='__main__':check()
