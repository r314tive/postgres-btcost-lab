"""Verify protocols, patches, results, decision bounds and returned rows."""
from pathlib import Path
from statistics import median
from fractions import Fraction
from collections import Counter
import hashlib,sys
from validate_density import compare
import prefix_suite as s,prefix_confirm as c,prefix_twins as twin,prefix_alias as alias
import prefix_adapt as ad,prefix_demo as demo,prefix_wire as wire
import prefix_cost as pc,prefix_index as pi,prefix_array as pa,reuse_pq,reuse_wire
R=Path(__file__).resolve().parents[1]
def builds():
    for v in pc.NAMES+pi.NAMES+pa.NAMES:
        body=(R/(v+'.patch')).read_bytes()
        assert body.count(b'--- a/')==1 and body.startswith(b'--- a/src/backend/utils/adt/selfuncs.c')
        sig=hashlib.sha256(body).hexdigest().encode()
        ok=(R/'checks'/f'{v}-8-PASS.txt').read_bytes()
        diff=(R/'checks'/f'{v}-32-FAIL.txt').read_bytes()
        assert b'All 243 tests passed' in ok and b'30 of 243 tests failed' in diff and sig in ok and sig in diff
        print(v,compare((R/'checks'/f'{v}-32-diff.txt').read_bytes()))
def normal(xs,vs,skip):
    count=0
    for t,x,f,m in xs:
        assert len(f)==len(vs)*(13 if x['params']['p']['extra']else 10)
        for v in vs:
            count+=sum(len(a)for (w,k),a in f.items()if w==v)
            old=m[v,'before'];new=m[v,'after']
            assert old=={k:r for k,r in new.items()if k!='t_by_id'}
            assert 't_by_id'in new and new['t_by_id'][1]==x['aux']['n']
    out={}
    for v in vs:
        vals=[];tot=0;gain=loss=0
        for a in ('prefix','full','any1'):
            cost=0
            for t,x,f,m in xs[skip:]:
                z=f[v,a]
                cost+=z[0]['b'];tot+=median(r['planning']+r['ms']for r in z)
                gain+=z[0]['b']<f['base',a][0]['b']
                loss+=z[0]['b']>f['base',a][0]['b']
            vals.append(cost)
        out[v]=sum(vals)
        print(v,vals,sum(vals),gain,loss,round(1000*tot))
    return out,count
def panels():
    rows=list(s.cases());more=list(c.cases())
    assert len(rows)==16 and len(more)==15
    a,m=normal(rows,s.NAMES,2)
    b,n=normal(more,c.NAMES,3)
    assert (m,n)==(6880,5670) and a['btadvance']==841
    assert b==dict(zip(c.NAMES,[2041,1610,1152,721,711,280]))
    for j in (0,1):
        for xs in (rows,more):
            t,x,f,meta=xs[j]
            assert x['aux']['old']['hit']is False and x['aux']['m']==(632,816)[j]
            assert f['project','prefix'][0]['b']==(536,690)[j]
            assert f['btadvance','prefix'][0]['b']==(5,7)[j]
        _,x,f,meta=rows[2+j]
        assert x['aux']['m']==1730 and x['aux']['old']['hit']==(not j)
        assert f['base','prefix'][0]['b']==(5,1451)[j]
    f=more[2][2]
    assert [f[v,'any1'][0]['b']for v in ('btadvance','btmiss')]==[522,11]
    assert len(list(demo.cases()))==1
def twincheck():
    rows=list(twin.cases())
    for tag,x,f,m in rows:
        a=x['aux']
        assert a['singleton']==1 and a['heavy']==a['n']-a['n']//4-1
        assert set(a['old']['keys']).isdisjoint({'rare','mass'})
        for v in twin.NAMES:
            for k in ('prefix','prefix_force_t_a','prefix_force_t_by_id'):
                assert f[v,k][0]['cost']==f[v,'hot_'+k][0]['cost']
    assert len(rows)==8
    print('twins',sum(len(r)for _,_,f,_ in rows for r in f.values()))
def aliascheck():
    xs=list(alias.cases())
    assert len(xs)==16
    for j in range(0,len(xs),2):
        tag,x,f,m=xs[j];_,y,g,n=xs[j+1]
        assert x['probe']==y['probe']and x['stats']==y['stats']and m==n
        for r in [x,y]:
            u=r['aux']
            assert u['locale']==['C','C']and u['id_rows']==2 and u['answer']==1
            assert u['candidates']==(u['n']-u['n']//4-1 if r['params']['hot']else 1)
        for att,z in x['aux']['stats_all'].items():
            assert {k for k in z if z[k]!=y['aux']['stats_all'][att][k]}<={'tableid'}
        assert all(f[key][0]['cost']==g[key][0]['cost'] for key in f)
        cold,hot=[alias.arms(d,'base') for d in (f,g)]
        r,i=cold[:2];h,i1=hot[:2]
        assert i==i1 and r<i<h and min(hot[2:])>=h and min(cold[2:])>=r
        # The remaining two actions are dominated by A for logical reads.
        # Minimax over A,I. p = probability of choosing A.
        u,v=Fraction(i,r)-1,Fraction(h,i)-1
        p=u/(u+v);risk=1+u*v/(u+v)
        assert 1+p*v==1+(1-p)*u==risk
        print(tag,r,i,h,'p_hot>',round((i-r)/(h-r),5),'Rdet',round(float(1+min(u,v)),3),
              'pA',round(float(p),4),'Rmix',round(float(risk),3))
    return xs
def adaptcheck():
    rows=list(ad.cases())
    assert len(rows)==9 and ad.script().encode()==(R/'notes/prefix-pair.sql').read_bytes()
    for tag,x,f,m in rows:
        p=x['params']['p'];n=p['n']
        for v in ad.NAMES:
            assert m[v,0]['stats']==m[v,1]['stats'] and m[v,0]['files']==m[v,1]['files']
            assert m[v,0]['idrows']==m[v,1]['idrows']==2
            assert m[v,0]['matches']==1 and m[v,1]['matches']==n-n//4-1
            for k in ad.QUERIES:
                assert f[v,0,k][0][2]==f[v,1,k][0][2]
                for h in (0,1):
                    assert len({(b,tuple(path),c)for b,path,c,*_ in f[v,h,k]})==1
                    if k=='adaptive':assert ('t_by_id'in f[v,h,k][0][1])==bool(h)
            if tag=='demo':
                assert ad.script()==x['probe']and [f['base',1,k][0][0]for k in ad.QUERIES]==[4014,118,113]
        for h in (0,1):
            b=[f['base',h,k][0][0]for k in ad.QUERIES]
            assert b[1]==(5 if p['n']==15864 else 3)+h*b[2]
    for v in ad.NAMES:
        prices=[[f[v,h,k][0][0]for k in ad.QUERIES] for tag,x,f,m in rows if tag!='demo'for h in (0,1)]
        print(v,'sum',[sum(col)for col in zip(*prices)],'Rmax',[max(r[i]/min(r)for r in prices)for i in range(3)])
        if v=='base':assert [sum(col)for col in zip(*prices)]==[21876,488,848]
def client():
    assert reuse_wire.CLIENT['source']==reuse_pq.fingerprint()
    assert all(wire.CLIENT[b]==reuse_wire.CLIENT[str(b)]for b in (8,32))
    xs=list(wire.cases())
    assert len(xs)==31
    cnt=sum(len(a)for _,_,z in xs for a in z.values())
    assert cnt==13160
    print('client measured',cnt)
    wire.report(xs)
def fallback():
    import prefix_choice as choice
    xs=list(choice.cases())
    assert len(xs)==16
    cnt=sum(len(rr)for _,_,z,_ in xs for rr in z.values())
    assert cnt==28800
    print('three texts measured',cnt)
    choice.report(xs)
if __name__=='__main__':
    builds();panels();twincheck();aliascheck();adaptcheck();client()
    if '--partial' not in sys.argv:fallback()
    print('OK prefix observations')
