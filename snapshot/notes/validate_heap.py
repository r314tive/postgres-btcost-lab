"""Replay seven heap experiments, independently check cost identities, the two-state
minimax certificate, the conditional MCV statistic and the physical-file guard."""
from fractions import Fraction as F
import hashlib
from pathlib import Path
from statistics import median
import heap_plan as hp,heap_pair as p,heap_wire as w,heap_local as m,heap_stale as s,heap_guard as g
import heap_review as rev,heap_fit as fit,heap_samefile as sf
from validate_density import compare
R=Path(__file__).resolve().parents[1]
def builds():
    for v in ['btheap','btheapdiag','btmcvheap','btmcvguard']:
        dig=hashlib.sha256((R/(v+'.patch')).read_bytes()).hexdigest().encode()
        ok=(R/'checks'/f'{v}-8-PASS.txt').read_bytes()
        fail=(R/'checks'/f'{v}-32-FAIL.txt').read_bytes()
        assert b'All 243 tests passed' in ok and dig in ok and dig in fail
        log=(R/'checks'/f'{v}-32-diff.txt').read_bytes()
        if v=='btheap':
            b=(R/'checks/base-32-diff.txt').read_bytes()
            pos=b.index(b'/expected/indirect_toast.out')
            assert log==b[:b.index(b'@@ -61,8 +61,8 @@',pos)]+b[b.index(b'@@ -70,8 +70,8 @@',pos):]
            print(v,'one omitted indirect_toast hunk')
        else:print(v,compare(log))
def verify_prices(raw):
    rows=list(rev.rows('heap_plan','btstride'))
    assert len(rows)==240
    for r in rows:
        k=r['k'];m=r['m'];z=raw[r['tag']][1]
        assert m==r['actual'] and r['equal_buffers']
        for a in ('a','ba'):
            b=z['btheap',k,a][0]
            io=r['ha_model'] if a=='a'else r['hb']
            if r['block']==32:io=(min if a=='a'else max)(io,m)
            assert abs(b['cost']-(r['common']+r['cpu_'+a[0]]+io))<.0101,(r,a,b['cost'])
def norm(x):return [{k:v for k,v in u.items()if k not in ('relfilenode','relallvisible')}for u in x['physical']]
def twins(raw):
    bounds=[]
    for tag,(x,z) in raw.items():
        q=x['params']
        if q['stage']!='heap_twins' or q['layout']!='cluster':continue
        y,w=raw[q['pair']+'-spread']
        assert x['stats']==y['stats'] and x['aux']==y['aux'] and norm(x)==norm(y)
        for key in ('sizes','offsets','rank_dot','corr_hex'):
            assert q[key]==y['params'][key]
        for k in range(1,9):
            def values(Z,key):return [Z['btstride',k,a][0][key]for a in q['arms'][1:]]
            assert values(z,'cost')==values(w,'cost')
            A=values(z,'b');B=values(w,'b')
            det=min(max(F(a,min(A)),F(b,min(B)))for a,b in zip(A,B))
            bounds.append((det,tag,k,A,B))
    assert len(bounds)==48
    high=max(bounds,key=lambda r:(r[0],r[4][0]))
    assert high==(F(41,11),'twin-b32-n24576-cluster',5,[11,41,11,41,45,45,384],[196,41,196,41,45,45,384]),high
    q=F(246,587)
    assert 1+(1-q)*F(30,11)==1+q*F(155,41)
    print('twins',high,'randomized',1+q*F(155,41))
def total(xs):return sum(len(a)for _,_,z,*_ in xs for a in z.values())
def fresh(xs):return [r for r in xs if r[1]['params']['stage']!='witness']
def timings(xs,names):
    def elapsed(z,arm,i):return (sum(z[arm,i,0])+sum(z[arm,i,1]))/2
    return [round(sum(median(elapsed(z,a,i)for i in range(9))for t,x,z,*_ in fresh(xs)),2) for a in names]
def main():
    builds()
    train=list(fit.rows(list(fit.tr.cases())))
    assert fit.sweep(train)[0]==fit.score(train,.937862)[0]==4932 and fit.score(train,'base')[0]==6541
    xs=list(hp.cases());raw={t:(x,z)for t,x,z in xs}
    assert len(xs)==len(raw)==30
    verify_prices(raw);twins(raw)
    wire=list(w.cases());pair=list(p.cases());local=list(m.cases())
    assert len(fresh(xs))==28 and all([t for t,*_ in each]==list(raw)for each in [wire,pair,local])
    for each in (wire,pair,local):
        for tag,x,*_ in each:
            y,_=raw[tag]
            assert x['stats']==y['stats'] and y['setup'].startswith(x['setup'])
    def path(u):return u['cost'],u['path'],u['b']
    for (tag,x,_,pq),(t,y,zz,c,occ,tm) in zip(pair,local,strict=True):
        z=raw[tag][1]
        for k in range(1,9):
            assert occ[k]==z['btstride',k,'ba'][0]['exact']
            assert path(pq['off',k])==path(c['off',k])==path(c['read',k])==path(z['btstride',k,'native'][0])
            assert path(pq['unit',k])==path(c['unit',k])
            mode='unit'if x['params']['block']==32 else 'off'
            assert path(pq[mode,k])==path(z['btheap',k,'native'][0])
            for a in m.ARMS:
                u=c[a,k];assert u['plan_b']==0 and u['b']==z['btstride',k,u['path']][0]['b']
    blocks=[sum(c[a,k]['b']for _,_,_,c,*_ in fresh(local) for k in range(1,9)) for a in m.ARMS]
    assert blocks==[25095,24599,25095,23002,24154]
    best=sum(min(z['btstride',k,a][0]['b']for a in x['params']['arms'][1:]) for _,x,z in fresh(xs)for k in range(1,9))
    assert best==15228
    print('B',blocks,'best',best)
    for mode in w.u.MODES:
        tt=w.u.table(fresh(wire),mode,names=w.NAMES)
        print(mode,[round(sum(v[k]for v in tt.values()),2)for k in w.NAMES])
    print('diagnostic',timings(pair,p.ARMS),'conditional',timings(local,m.ARMS))
    print('ANALYZE',[sum(median(r[5][k])for r in local)for k in ('off','collect')])
    stale=list(s.cases());guard=list(g.cases())
    assert len(stale)==len(guard)==12
    for (tag,x,z),(t,y,h)in zip(stale,guard,strict=True):
        assert tag==t
        for arm in s.ARMS:
            for k in range(1,9):
                assert path(z['fresh',arm,k][0])==path(h['fresh',arm,k][0])
                ref={'local':'off','mix':'unit'}.get(arm,arm)
                assert path(z['stale',ref,k][0])==path(h['stale',arm,k][0])
    same=list(sf.cases())
    for (tag,x,z),(t,y,h)in zip(stale,same,strict=True):
        assert tag==t
        assert all(path(z[key][0])==path(h[key][0])for key in z)
    for case,target in [(stale,[7249,12928,7322,12136]),(guard,[7249,7249,7322,7322]),(same,[7249,12928,7322,12136])]:
        for phase in ('stale','fresh'):
            b=[sum(z[phase,a,k][0]['b']for _,x,z in case for k in range(1,9))for a in s.ARMS]
            assert b==(target if phase=='stale'else [7249,6322,7322,7187])
            print(phase,b)
    plans=total(xs)+total(stale)+total(guard)+total(same)+sum(len(r[3])for a in (pair,local)for r in a)
    calls=sum(total(r)for r in (pair,local,wire))
    loads=sum(len(r)for r in (xs,pair,local,wire,stale,guard,same))
    assert (loads,plans,calls)==(156,47952,99360)
    print('heap:',loads,'loads,',plans,'warm plans,',calls,'client calls')
if __name__=='__main__':main()
