"""Independent checks for run-results.md, no PostgreSQL required."""
from math import ceil,isclose
from collections import Counter
import hashlib
if __package__:
    from . import run_new as r,run_impact as impact,run_isolate as iso,run_limits as lim,run_speed as speed,run_joint as jo
else:
    import run_new as r,run_impact as impact,run_isolate as iso,run_limits as lim,run_speed as speed,run_joint as jo
h=r.rh
def scores(xs,versions,ref):
    for v,n in versions.items():
        rows=[(row,z[ref,m,k,a]) for _,x,z in xs for (w,m,k,a),row in z.items() if w==v and a=='native']
        assert len(rows)==n[0]
        assert all(q['total_b']==q['b']+q['plan_b'] and q['b']>=q['best'] for q,b in rows)
        values=(sum(q['total_b']for q,b in rows),sum(q['b']<b['b']for q,b in rows),sum(q['b']>b['b']for q,b in rows))
        assert values==n[1:],(v,values,n)
        print(v,len(rows),values)
def check():
    vs=h.p.NAMES[1:]+h.NAMES+['bmfrechet','bmisolate']
    folder=h.t.ROOT/'checks'
    def sections(v):
        data=(folder/(v+'-32-diff.txt')).read_bytes().split(b'diff -U3 ')[1:]
        return {s.split(b'.out ')[0].split(b'/')[-1]:hashlib.sha256(s).hexdigest()for s in data}
    base=sections('base')
    for v in vs:
        patch=hashlib.sha256((h.t.ROOT/(v+'.patch')).read_bytes()).hexdigest().encode()
        ok=(folder/(v+'-8-PASS.txt')).read_bytes()
        bad=(folder/(v+'-32-FAIL.txt')).read_bytes()
        assert b'All 243 tests passed' in ok and b'30 of 243 tests failed' in bad and patch in bad and patch in ok
        d=sections(v)
        assert base.keys()==d.keys() and len(d)==30
        delta=[i for i in d if d[i]!=base[i]]
        assert set(delta)<={b'indirect_toast'}
        print('regressions',v,delta)
def fresh():
    xs=list(r.cases())
    scores(xs,dict(base=(192,226669,0,0),bmshrink=(192,172706,47,36),bmdual=(192,218417,47,24),
                   bmcover=(192,218808,44,26),bmrange=(192,222533,42,52),bmsure=(192,172706,47,36),
                   bmfrechet=(192,222391,42,44)),'base')
    for v in ('bmcover','bmrange','bmfrechet'):
        errors=[]
        for tag,x,z in xs:
            for (w,m,k,a),q in z.items():
                if w!=v or a!='native' or not q['cover']:continue
                l=q['cover'][-1]
                b=z['base',m,k,'ai' if l[0]else 'ia']['heap']
                pred=ceil(l[-3])
                errors.append((abs(pred-b),pred,b,tag,k,m))
        print(v,len(errors),max(errors))
    return xs
def limits():
    xs=list(lim.cases())
    assert len(xs)==12
    for tag,x,z in xs:
        for v in lim.NAMES:
            row=z[v,16384,'both','native']
            assert row['n']==60000 and z[v,16384,'both','ai']['androws']==60000
            if v=='base':continue
            u,w,both,short,prior,post=row['joint'][0]
            assert isclose(prior,.60,rel_tol=1e-6)
            if v=='bmfrechet':assert isclose(post,.55,rel_tol=1e-6)
            else:assert post<.55
            if tag.endswith('front'):
                sizes={tr[7]:tr[1] for tr in row['trace']}
                assert w==both==0 and u==sizes[0]
                assert jo.bounds(100000,75000,80000,int(u),0,0,0,int(sizes[1]))==(55000,75000)
                print(tag,v,sizes,post*100000,row['path'],row['b'])
    scores(xs,dict(base=(24,22710,0,0),bmshrink=(24,19842,11,0),bmrange=(24,19842,11,0),
                   bmfrechet=(24,22242,3,0)),'base')
def effects():
    ys=list(impact.cases())
    assert len(ys)==144 and len(list(iso.cases()))==216
    for tag,v,m,k,n,g,d,locks,bs in ys:
        assert sum(a[0]for a in d)==2*n*int(v!='base')
        assert len(locks)==2*int(v!='base' and n>0)
    print('planning-only checked')
if __name__=='__main__':
    check()
    scores(list(h.cases()),dict(bmshrink=(654,257639,0,0),bmrun=(654,315187,22,58),bmside=(654,268662,3,24),
        bmdual=(654,336441,24,88),bmcover=(654,357205,40,123),bmrange=(654,316568,38,72),
        bmsure=(654,262403,12,24)),'bmshrink')
    xs=fresh()
    limits()
    effects()
    speed.report(list(speed.cases()))
    print('all run series checked')
