"""Replay all wire and plan controls. Conditional geometry verification."""
from pathlib import Path
from collections import Counter
import hashlib,math
from validate_density import compare
import separator_wire as s, separator_fill as h, separator_cost as sc, separator_unit as su
import separator_same as same,separator_bound as bound,separator_demo as demo
import separator_sanity as sanity
R=Path(__file__).resolve().parents[1]
def builds():
    for v in sc.NAMES+su.NAMES+['btsepjump']:
        data=(R/(v+'.patch')).read_bytes()
        if v=='btsepjump':assert data==(R/'btsepunit.patch').read_bytes()+(R/'btstride.patch').read_bytes()
        elif v in sc.NAMES:assert data.count(b'--- a/')==1
        else:assert data.count(b'--- a/')==2
        sig=hashlib.sha256(data).hexdigest().encode()
        ok=(R/'checks'/f'{v}-8-PASS.txt').read_bytes()
        diff=(R/'checks'/f'{v}-32-FAIL.txt').read_bytes()
        assert b'All 243 tests passed' in ok and b'30 of 243 tests failed' in diff and sig in ok and sig in diff
        print(v,compare((R/'checks'/f'{v}-32-diff.txt').read_bytes()))
def uniform(n,k,m,j):
    # Uniform group length g is an explicit assumption, established
    # externally here by the full MCV and counts in each test fixture.
    assert n%k==0 and 1<=j<m
    g=n//k;u=g//math.gcd(g,j)
    low=(n-1+m-1)//m
    high=(n-2)//(m-1)
    return [l for l in range(((low+u-1)//u)*u,high+1,u) if g//math.gcd(g,l)==j]
def run(xs):
    total=Counter()
    for tag,x,z,cnt,f in xs:
        cnt=cnt.copy()
        q=x['params'];aux=x['aux']
        m=q['leaves'];j=q['cut'];n=q['n'];b=q['block'];k=q['actual']
        l=sc.cap(b,q.get('ff',90));default=sc.cap(b)
        cells=aux['leaves']
        assert m==len(cells)==1+(n-2)//l and sum(c[4]for c in cells)==n
        assert all(c[4]==l for c in cells[:-1]) and 2<=cells[-1][4]<=l+1
        assert [i for i,row in enumerate(cells)if i and row[1]==0]==q['cuts']
        assert bool(q['plate']=='control')==(k not in (m+1,m+2))
        if q['plate']=='pack':
            assert q['cap']==l
            assert len(aux['tenant'][0][1])==k and all(round(a*n)==n//k for a in aux['tenant'][0][1])
            if j<m:
                assert uniform(n,k,m,j)==[l]
                total['inferred_capacity']+=1
                total['inexact_default']+=int(l!=default)
        for v in s.NAMES:
            for mode in s.c.MODES:
                for r in range(1 if v=='btmeter'else 2):
                    for i in range(q['runs']):
                        obs=z[v,mode,r,i]
                        total['instrumented_calls' if v=='btmeter'else'calls']+=len(obs)
                        if mode!='auto':continue
                        c=0;wsum=0
                        for rec in obs:
                            key=rec['k']
                            if c<5 or wsum<=0:
                                c+=1
                                wsum+=round(100*f[v,'native',key][0]['cost'])+500-round(100*f[v,'generic',key][0]['cost'])
                        total['auto']+=1
                        cnt[v,'auto',8-c]-=1
            assert all(cnt[v,'auto',i]==0 for i in range(9))
        total['plans']+=sum(len(rr)for rr in f.values())
        for key in range(1,9):
            for v in s.V:
                expected=int(v in ('btseproot','btseptid') and q['plate']!='control')
                assert all(a['plan_b']==expected for a in f[v,'native',key]),(tag,v,key)
            if q['plate']=='control':
                for v in sc.NAMES+su.NAMES:
                    assert s.plan(f[v,'i',key][0])==s.plan(f['base','i',key][0])
                continue
            for u in f['btmeter','i',key]:
                state=tuple(u[z]for z in ('search','pages','forced2','b'))
                assert state==(j,m,max(0,m-j-1)*l,m+j+1),(tag,key,state)
                total['observations']+=1
            total[q['plate']]+=1
            for v in sc.NAMES+su.NAMES:
                cut=j if v in ('btseproot','btseptid')else m
                est=sc.price(n,m,cut,default)if v in sc.NAMES else su.price(b,m,cut,default)
                assert abs(est-f[v,'i',key][0]['cost'])<.0051,(tag,v,key,est,f[v,'i',key][0]['cost'])
                total['estimates']+=1
    return total
def compare_pairs(xs):
    groups={}
    for t,x,z,cnt,f in xs:
        q=x['params'];a=x['aux']
        if q['plate']=='control':continue
        sig=(a['same'],sorted(a['groups']),a['actual'],q['n'],q['sizes'],q['offsets'],x['physical'][-1]['relpages'])
        assert groups.setdefault(q['group'],sig)==sig
    assert len(groups)==9
def extras():
    xx=list(same.cases());assert len(xx)==4
    for (tag,x,z),ref in zip(xx,[(1,6,1044,8),(4,5,0,10),(20,20,0,41),(1,20,4644,22)],strict=True):
        assert sum(len(a)for a in z.values())==112
        assert all(tuple(u[i]for i in ('search','pages','forced2','b'))==ref for u in z['btmeter','i',7])
    assert xx[0][1]['aux']['id_order']!=xx[1][1]['aux']['id_order']
    assert xx[2][1]['aux']['id_order']==xx[3][1]['aux']['id_order']
    assert xx[2][1]['stats']==xx[3][1]['stats']
    ds=list(demo.cases());assert len(ds)==2
    for tag,x in ds:
        for part in x['parts']:
            a,u,b,v=[doc['Plan']for doc in part['plans']]
            assert (u['Total Cost']==v['Total Cost'])==(part['v']=='base')
            def pair(r):return r['Index Searches'],r['Local Hit Blocks']+r['Local Read Blocks']
            assert (pair(u),pair(v))==(((69,139),(23,93))if x['params']['block']==8 else ((15,31),(5,21)))
def main():
    builds();extras()
    cs=list(sanity.cases())
    assert len(cs)==16 and sum(c for t,c,r in cs)==11520 and sum(r for t,c,r in cs)==2692032
    print('full answers',sum(c for t,c,r in cs),'rows',sum(r for t,c,r in cs))
    w=list(s.cases());p=list(h.cases())
    assert len(w)==20 and len(p)==12
    compare_pairs(w);assert len(list(bound.pairs(p)))==40
    t=run(w+p)
    assert t['calls']==32*16*3*15*8 and t['instrumented_calls']==32*3*15*8
    assert t['plans']==32*17*(8*8*3+8) and t['auto']==32*17*15
    assert t['estimates']==30*8*4 and t['observations']==30*8*3
    print('validated',dict(t),'and 448 controlled plans on two equal-MCV pairs')
if __name__=='__main__':main()
