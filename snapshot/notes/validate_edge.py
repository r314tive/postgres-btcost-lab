"""Verify the stored plans, controls, censuses and patch-specific claims."""
from collections import Counter
import hashlib,sys
from fractions import Fraction as F
if __package__:
    from . import edge_fence as f,edge_transfer as tr,edge_impact as impact,edge_time as tm
else:
    import edge_fence as f,edge_transfer as tr,edge_impact as impact,edge_time as tm
e=f.e
def builds():
    folder=e.t.ROOT/'checks'
    def sections(v):
        data=(folder/(v+'-32-diff.txt')).read_bytes().split(b'diff -U3 ')[1:]
        return {s.split(b'.out ')[0].split(b'/')[-1]:hashlib.sha256(s).hexdigest()for s in data}
    base=sections('base')
    for v in ['bmflip','bmshared','bmleaf','bmturn','bmends','bmagree','bmspan','bmsteps']:
        patch=hashlib.sha256((e.t.ROOT/(v+'.patch')).read_bytes()).hexdigest().encode()
        ok=(folder/(v+'-8-PASS.txt')).read_bytes()
        bad=(folder/(v+'-32-FAIL.txt')).read_bytes()
        assert b'All 243 tests passed' in ok and b'30 of 243 tests failed' in bad and patch in bad and patch in ok
        d=sections(v)
        assert base.keys()==d.keys() and len(d)==30
        delta=[i for i in d if d[i]!=base[i]]
        assert set(delta)<={b'indirect_toast'}
        print('regressions',v,delta)
def span():
    for rpc,seq in ((1,1),(4,1),(1,2),(3.3,1.1),(10,0)):
        dp=[0.]
        for d in range(1,151):
            dp.append(max((seq if i==1 else rpc)+dp[d-i]for i in range(1,d+1)))
            assert abs(dp[d]-(d//2*max(rpc,2*seq)+d%2*seq))<1e-8
def totals(xs,n,values):
    for v,target in values.items():
        rows=[q for _,_,z in xs for (w,m,k,a),q in z.items() if w==v and a=='native']
        assert len(rows)==n and sum(r['total_b']for r in rows)==target
        assert all(r['total_b']==r['b']+r['plan_b']and r['b']>=r['best'] for r in rows)
    print(n,values)
def pairs():
    info={k:(x,z,a,i)for k,x,z,a,i in f.cases()}
    assert len(info)==8
    for k,(x,z,a,i)in info.items():
        r=z['bmsteps',16384,'Q','native']
        assert r['plan_b']==6 and (r['b']==r['best'])==(k!='U')
        assert [(d[5],d[6])for d in r['fences']]==a[260::261]
        assert r['fences'][0][7]==(261 if k in 'SUR' else 2)
    for k,w,expected in [('U','S',F(189,34)),('D','S',F(27,4)),('L','R',F(198,25)),('T','R',F(199,25)),('F','R',F(8))]:
        x,z,a,i=info[k]
        y,u,b,j=info[w]
        assert x['stats']==y['stats'] and i==j
        if k in 'UDL':assert a[:314]==b[:314]and a[-314:]==b[-314:]
        if k in 'UD':assert set(a)&set(i)==set(b)&set(j)=={(34,1)}
        if k=='U':
            for v in f.NAMES:
                one=z[v,16384,'Q','native'];two=u[v,16384,'Q','native']
                assert all(one[h]==two[h]for h in ('path','plan_b','cost','joint','fences','edges','spans'))
                assert [l[1:]for l in one['trace']]==[l[1:]for l in two['trace']]
        rows=[q['base',16384,'Q','native']for q in (z,u)]
        vals={arm:tuple(F(s['prices'][arm],s['best'])for s in rows)for arm in e.c.CTRL}
        assert min(max(pair)for pair in vals.values())==expected
        l,r=vals['ai'][0],vals['a'][1]
        assert all((a>=1 and b>=r)or (a>=l and b>=1)for a,b in vals.values())
        p=(l-1)/(l+r-2)
        assert p+(1-p)*l==p*r+1-p
        print(k,w,'pure',expected,'mixed',p+(1-p)*l)
def replay():
    totals(list(e.e.cases()),870,dict(bmflip=443159,bmshared=465381,bmside=464618))
    xs=list(e.cases())
    totals(xs,870,dict(bmshrink=450187,bmleaf=450187,bmends=448055,bmagree=454494))
    count=Counter()
    for tag,x,z in xs:
        for (v,m,k,a),q in z.items():
            if v!='bmleaf':continue
            old=z['bmshrink',m,k,a]
            for s in ('path','b','plan_b','cost','trace','joint'):
                def value(q):return [l[1:]for l in q[s]]if s=='trace' else q[s]
                if value(q)!=value(old):count[a,s]+=1
    assert count=={('generic','cost'):14,('native','trace'):14,('native','joint'):8,('native','cost'):10}
    print('differences',count)
def main():
    span();builds();pairs()
    totals(list(tr.b.cases()),24,dict(base=2352,bmleaf=2466,bmturn=4838,bmends=4941,bmspan=2515))
    totals(list(tr.n.cases()),192,dict(base=309776,bmleaf=294153,bmturn=288059,bmends=294280,bmagree=295943,bmspan=288665))
    assert len(list(impact.cases()))==504
    if '--early'in sys.argv:return
    replay()
    xs=list(tr.cases());assert len(xs)==48
    totals(xs,445,dict(bmshrink=482786,bmturn=472612,bmspan=468041,bmsteps=466285))
    tr.report(xs)
    tm.report(list(tm.cases()))
    print('all edge series checked')
if __name__=='__main__':main()
