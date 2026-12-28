"""Replay both price changes, verify independent cost reconstruction and all raw calls."""
from pathlib import Path
import math,hashlib
from statistics import median
import tid_plan as p,heap_review as rev,tid_repeat as repeat,tid_ndv as n,tid_edge as edge
import tid_jumps as jumps,tid_only as only,tid_sql
from validate_density import compare
R=Path(__file__).resolve().parents[1]
def builds():
    for v in ['bttid','bttidndv','btedgeonly']:
        data=(R/(v+'.patch')).read_bytes()
        if v=='btedgeonly':
            assert data.count(b'--- a/')==1 and b'--- a/src/backend/utils/adt/selfuncs.c' in data
            assert b'application_name' not in data
        else:assert data.endswith((R/'btstride.patch').read_bytes())
        h=hashlib.sha256(data).hexdigest().encode()
        ok=(R/'checks'/f'{v}-8-PASS.txt').read_bytes()
        diff=(R/'checks'/f'{v}-32-FAIL.txt').read_bytes()
        assert b'All 243 tests passed' in ok and b'30 of 243 tests failed' in diff and h in ok and h in diff
        print(v,compare((R/'checks'/f'{v}-32-diff.txt').read_bytes()))
def elements(z):return sum(map(len,z.values()))
def heap(xs,ys):
    bad=[];dis=[];ins=[]
    for (tag,x,z,price,occ),(t,y,h,paths,o,raw)in zip(xs,ys,strict=True):
        assert tag==t and x['stats']==y['stats'] and x['setup']==y['setup'] and occ==o
        q=x['params'];T=x['physical'][0]['relpages'];rho=rev.real4(x['stats'][0]['correlation'])
        for k,D in enumerate(occ,1):
            m=q['sizes'][k-1];P=rev.pages(m,T);low=math.ceil(T*rev.real4(m/q['n']))
            H=4*P+rho**2*(3+low-4*P)
            bm=rev.io(P,T)
            for arm in p.ARMS:
                u=z[arm,k,'native'][0]
                if any(u[b]!=paths[arm,k][b] for b in ('cost','path','b')):dis.append((tag,k,arm,u['cost'],paths[arm,k]['cost']))
                w=rho**2
                if arm=='one'and m<=T and P>low:w=max(w,min(1,(P-D)/(P-low)))
                a=4*P+w*(3+low-4*P);b=bm
                if arm in ('unit','read'):a,b=min(H,m),max(bm,m)
                if arm in ('tid','fast','prior','plain'):
                    a=.625*m+{'tid':D,'fast':D,'prior':P,'plain':0}[arm]
                    b=max(.625*m+min(m,T) if arm=='fast' else a,bm)
                for act,est in [('a',a+price[k]+m*.0125),('ba',b+price[k]+m*.015+.00025)]:
                    v=z[arm,k,act][0]['cost']
                    if abs(v-est)>.0101:bad.append((tag,k,arm,act,v,est,m,D,low,P))
                if paths[arm,k]['plan_b']>0:ins.append((tag,k,arm,paths[arm,k]['plan_b']))

    assert not (bad or dis or ins),(bad[:3],dis[:3],ins[:3])
    for tag,x,z,paths,occ,raw in p.c.fresh(ys):
        for k in range(1,9):
            assert len({paths[a,k]['path'] for a in ('prior','fast','tid')})==1
    print('heap reconstruction',len(xs)*8*len(p.ARMS)*2,'prices, plans',len(xs)*8*len(p.ARMS))
def skip(xs,phases,one_cell):
    checked=0
    for tag,x,z,paths,f,raw in xs:
        q=x['params'];N=q['n'];P=x['physical'][-1]['relpages'];K=q['actual']
        assert x['physical'][-1]['reltuples']==N
        assert all(u['plan_b']==0 for u in paths.values())
        for phase in phases:
            k=K if phase!='stale'else round(N/4)
            fc=2*P+.00625*N+.25*min(k,N/32)
            for key in range(1,9):
                def V(a):return f[phase,a,'i',key][0]['cost']
                assert V('prior')==V('off')==V('unit')
                expected=[fc, 2*P+.014*N,fc*min(1,(k+1)/P), fc if k+1>P else V('off')-4.0125]
                for a,val in zip(n.ARMS[3:],expected,strict=True):
                    assert abs(V(a)-val-4.0125)<.0051,(tag,phase,key,a,V(a),val+4.0125)
                    checked+=1
                for a in n.ARMS[3:]:
                    for act in ('a','ba'):
                        assert f[phase,'prior',act,key][0]['cost']==f[phase,a,act,key][0]['cost']
        if not one_cell:
            for k in range(1,9):
                for a in q['arms'][1:]:
                    assert f['fresh','off',a,k][0]['b']==f['stale','off',a,k][0]['b']
                assert paths['stale','flat',k]['path']==paths['fresh','flat',k]['path']
    print('skip reconstruction',checked)
def twins(xs):
    groups=sorted(set(x['params']['group']for tag,x,*_ in xs))
    assert len(groups)==8
    for group in groups:
        a,b=sorted([row for row in xs if row[1]['params']['group']==group],key=lambda r:r[1]['params']['extra'])
        x,y=a[1],b[1]
        assert x['aux']['same']==y['aux']['same']
        assert x['probe']==y['probe']and x['labels']==y['labels']
        assert x['params']['order']==y['params']['order'][::-1]
        assert [r for r in x['stats']if r['attname']!='tenant_id']==[r for r in y['stats']if r['attname']!='tenant_id']
        assert [(r['relname'],r['relpages'],r['reltuples'])for r in x['physical']]==[(r['relname'],r['relpages'],r['reltuples'])for r in y['physical']]
        P=x['physical'][-1]['relpages']
        assert (x['params']['actual'],y['params']['actual'])==(P-1,P)
        for k in range(1,9):
            def val(row,arm,act):
                return row[4]['bttidndv',arm,act,k][0]['cost']
            assert abs(val(b,'fit','i')-val(a,'fit','i')-.25)<.011
            assert val(b,'off','i')>val(a,'off','i')
            for act in ('a','ba'):
                assert val(a,'off',act)==val(b,'off',act)
                assert a[4]['base','off',act,k][0]['b']==b[4]['base','off',act,k][0]['b']
    print('one-cell pairs',len(groups))
def static_only(xs,ed):
    seen={};flips={'base':0,'btedgeonly':0}
    for tag,x,z,cnt,f in xs:
        q=x['params'];N=q['n'];P=q['target_pages'];K=q['actual']
        if q['stage']=='repeat':
            orig=next(row[1]for row in ed if row[0]==tag)
            assert x['aux']==orig['aux'] and x['stats']==orig['stats'] and x['setup']==orig['setup']
        grp=q['group']
        if grp in seen:
            y,g=seen[grp]
            assert x['aux']['same']==y['aux']['same'] and x['probe']==y['probe']
            assert q['order'][:2]==y['params']['order'][:2][::-1]
            assert abs(K-y['params']['actual'])==1
            if q['stage']=='edge':
                assert {K,y['params']['actual']}=={P,P-1}
                for v in flips:
                    flips[v]+=sum(f[v,'native',k][0]['path']!=g[v,'native',k][0]['path']for k in range(1,9))
        else:seen[grp]=(x,f)
        charge=(2*P+.00625*N+.25*min(K,N/32))*min(1,(K+1)/P)+4.0125
        for k in range(1,9):
            assert abs(f['btedgeonly','i',k][0]['cost']-charge)<.0051
            assert abs(f['base','i',k][0]['cost']-jumps.model(N,P,K)[-1])<.0051
    print('static edge changes',flips)
    assert len(seen)==12
def main():
    builds()
    anchors=list(repeat.cases());assert len(anchors)==8
    old={t:x for t,x,*_ in repeat.raw.cases()}
    for tag,x,*_ in anchors:
        a=old[x['params']['source']]
        assert a['setup']==x['setup'] and a['stats']==x['stats']
        assert x['params']['order'][2:4]==['btstrideblend']*2
    xp=list(p.cases());xc=list(p.c.cases())
    assert len(xp)==len(xc)==36 and len(p.c.fresh(xc))==32
    heap(xp,xc)
    nd=list(n.cases());ed=list(edge.cases())
    assert len(nd)==24 and len(ed)==16
    skip(nd,n.PHASES,False)
    skip(ed,['bttidndv'],True)
    twins(ed)
    assert len(list(jumps.table(ed)))==8
    static=list(only.cases())
    assert len(static)==24
    static_only(static,ed)
    plans=sum(elements(r[2])for r in xp)+sum(len(r[3])for r in xc)+sum(len(r[3])+elements(r[4])for r in nd+ed)
    calls=sum(elements(r[2])for r in xc+nd+ed+anchors)
    loads=len(xp+xc+nd+ed+anchors)
    assert (loads,plans,calls)==(120,69920,153216),(loads,plans,calls)
    loads+=len(static)
    plans+=sum(elements(r[4])for r in static)
    calls+=sum(elements(r[2])for r in static)
    assert (loads,plans,calls)==(144,89120,187776),(loads,plans,calls)
    assert len(list(tid_sql.cases()))==2
    print('tid:',loads,'loads,',plans,'warm plans,',calls,'client calls + 2 SQL loads with 16 extra plans')
if __name__=='__main__':main()
