"""Replay episodes and compare prepared-state counters, cardinalities and work."""
from collections import Counter
import budget_results as s, budget_trace as b, budget_paths as p,budget_calls as w
import budget_demo as demo,budget_diag as diag,reuse_pq,reuse_wire
from statistics import median
H={'adaptive':2,'closed':2,'q2':2,'q8':8,'q32':32,'q128':128}
def before():
    _,x=next(diag.cases())
    obs=x['parts'][0]['plans'][0]['Plan']['ranks']
    assert next(a for a in obs if a['grp']=='bulk')['observed_hits']==[8987,8988,8989]
    cnt=0
    for (tag,x,d),(tk,y,z,cc) in zip(b.cases(),b.old.cases(),strict=True):
        assert tag==tk and x['stats']==y['stats'] and x['setup']==y['setup']
        for (v,mode,k,i),rr in d.items():
            cnt+=len(rr)
            assert all(a==rr[-1]['G']for a in cc[v,mode,k])
            if mode=='auto'and k=='adaptive':
                assert rr[0]['key']==rr[5]['key']=='absent' and rr[5]['generic']
                if x['params']['block']==8 and x['params']['tenants']==47 and v=='base':
                    assert rr[0]['b']==4 and rr[5]['b']==5288 and rr[5]['discard']==15864
    assert cnt==5760
    print('previous episodes',cnt)
def known(tag,x):
    q=x['params']
    if q['plate']=='alias':
        a=q['p']['n']
        return dict(absent=0,probe=a-a//4-1 if q['hot']else 1)
    return {k:m for k,m,hit in p.fresh.groups(q)}
def test(plans,calls):
    count=0;plans_n=0;wire_n=0;warm=Counter()
    assert len(plans)==len(calls)==26
    assert reuse_wire.CLIENT['source']==reuse_pq.fingerprint()
    assert all(w.p.old.w.CLIENT[b]==reuse_wire.CLIENT[str(b)]for b in (8,32))
    for (tag,x,d),(tk,y,z,cc)in zip(plans,calls,strict=True):
        truth=known(tag,x)
        assert tag==tk
        calls_n=10 if x['params']['plate']=='alias'else 12
        assert len(d)==2*3*8*2
        for (v,mode,k,i),rr in d.items():
            assert len(rr)==calls_n
            plans_n+=len(rr)
            for j,r in enumerate(rr):
                if k in H:
                    m=truth[r['key']]
                    assert r['first']==min(m,H[k]) and r['before']>0
                    assert ('t_by_id'in r['scans'])==(m>=H[k]),(tag,v,mode,k,r)
                    if k in ('q2','q8','q32'):
                        assert r['preread']=='t_a',(tag,v,mode,k,r)
                        delta=r['b']-r['before']-int(m>=H[k])*d[v,mode,'id',i][j]['b']
                        if i<0 and delta:warm[delta]+=1
                        else:assert delta==0
                    if i==0 and k=='q2'and mode=='custom'and v=='base'and calls_n==12 and j<6:
                        count+=int('t_by_id'in r['scans'])
        wire_n+=sum(len(a)for a in z.values())
        assert len(cc)==48 and all(len(a)==10 for a in cc.values())
    assert warm=={4:11,6:6}
    print('warmup additivity exceptions',warm)
    assert plans_n==26880 and count==40 and wire_n==107520
    print('plan checks',plans_n,'libpq',wire_n,'including warmup',int(wire_n*5/4))
    return list(s.raw(plans,calls))
def repro(plans):
    tag,x,d=next(demo.cases())
    g=next(data for t,_,data in plans if t==tag)
    for k,rr in d.items():
        for j,(r,q) in enumerate(zip(rr,g[k],strict=True)):
            # Standalone SQL has no warmup. Its first I scan on each build
            # took 147 instead of 144. Record the difference explicitly.
            assert r['b']-q['b']==(3 if k[2]=='adaptive'and j==2 else 0)
            for col in ('key','n','first','scans','cost','G','C'):
                assert r[col]==q[col],(k,col,r,q)
    assert d['base','auto','adaptive',0][10]['b']==6485
    assert d['base','auto','q8',0][10]['b']==4
    print('standalone demo',sum(len(rr)for rr in d.values()))
if __name__=='__main__':
    before()
    a=list(p.cases());c=list(w.cases())
    assert len(test(a,c))==1404
    repro(a)
    print('OK budget observations')
