"""Replay all raw plans, query fixtures, client payloads, and held-out cost changes."""
from pathlib import Path
import hashlib
from statistics import median
import stride_plan as p,stride_fit as f,stride_train as tr,stride_test as tst,stride_wire as w
import stride_stats as st,stride_sanity as san,stride_replay as replay,stride_audit as audit
import stride_pair as pair,stride_switch as switch
from validate_density import compare
R=Path(__file__).resolve().parents[1]
def builds():
    assert switch.patch((R/'btstrideblend.patch').read_bytes())==(R/'btstrideswitch.patch').read_bytes()
    for v in ['btstride','btstrideprice','btstrideblend','btstrideswitch']:
        data=(R/(v+'.patch')).read_bytes()
        assert data.endswith((R/'btstride.patch').read_bytes())
        h=hashlib.sha256(data).hexdigest().encode()
        ok=(R/'checks'/f'{v}-8-PASS.txt').read_bytes()
        diff=(R/'checks'/f'{v}-32-FAIL.txt').read_bytes()
        assert b'All 243 tests passed' in ok and h in ok and h in diff
        print(v,compare((R/'checks'/f'{v}-32-diff.txt').read_bytes()))
def frontier(xs):
    points=[]
    for tag,x,z in xs:
        q=x['params']
        if q['stage']=='anchor':continue
        for k in range(1,9):
            def value(arm,key):return median(u[key] for u in z['btstride',k,arm])
            costs={a:value(a,'cost') for a in q['arms'][1:]}
            times={a:value(a,'us') for a in q['arms'][1:]}
            assert len(times)==7
            if costs['a']>1.01*costs['ba'] and min(times,key=times.get)=='a':
                loss=min(v for a,v in times.items()if a!='a')/times['a']
                points.append((loss,tag,k,times,costs,z['base',k,'native'][0]['path'],z['btstrideblend',k,'native'][0]['path']))
    assert len(points)==8 and max(points)[:3]==(66/38,'short-b32-g3-k6017',3)
    print('strict BA/A inversion',len(points),max(points))
def measures(xs):
    return sum(len(zz)for _,_,z,*_ in xs for zz in z.values())
def main():
    builds()
    old=list(p.cases())
    assert len(old)==40 and measures(old)==46080
    audit.regular(old)
    train=list(tr.cases())
    assert len(train)==12 and measures(train)==27648
    tr.report(train)
    for b,x in ((8,.02855),(32,.00914)):
        f.fit(train,b)
        assert round(f.fit(train,b,True)[2],5)==x
    tests=list(tst.cases())
    assert len(tests)==30 and measures(tests)==34560
    audit.regular([r for r in tests if r[1]['params']['stage']=='short'])
    audit.prices(tests)
    audit.paired(tests)
    frontier(tests)
    wire=list(w.cases())
    assert len(wire)==30 and measures(wire)==64800
    for (tag,x,z),(t,y,*_) in zip(tests,wire,strict=True):
        assert (tag,x['stats'],x['params']['offsets'])==(t,y['stats'],y['params']['offsets'])
        assert x['setup'].startswith(y['setup'])
    st.report(wire)
    chosen=list(replay.cases())
    assert len(chosen)==5 and measures(chosen)==14880
    for tag,x,z in chosen:
        original=next(y for t,y,*_ in wire if t==tag)
        assert original['stats']==x['stats'] and original['setup']==x['setup']
    replay.report(chosen)
    checks=list(san.cases())
    assert len(checks)==16 and sum(r[1] for r in checks)==8640 and sum(r[2] for r in checks)==2019024
    paired=list(pair.cases())
    assert len(paired)==28 and measures(paired)==16128
    for tag,x,z,paths in paired:
        _,orig,old=next(r for r in tests if tag==r[0])
        assert x['stats']==orig['stats'] and orig['setup'].startswith(x['setup'])
        for k in range(1,9):
            assert tuple(paths[a,k]['plan_b']for a in pair.ARMS)==(0,1,1)
        for (arm,k),u in paths.items():
            ref=old['btstrideblend'if arm=='use'else 'btstride',k,'native'][0]
            assert all(ref[j]==u[j] for j in ('path','n','cost','b')),(tag,arm,k,u,ref)
    pair.report(paired)
    print('stride: 161 loads, 108960 warm plans + 8640 answer checks, 95808 client calls')
if __name__=='__main__':main()
