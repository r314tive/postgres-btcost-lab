"""Replay projected paths against PG, prices against EXPLAIN, choices and complete results."""
from statistics import median
from pathlib import Path
import hashlib,json,itertools
import validate_density as vd
import phase_math as m,phase_decide as d,phase_hidden as hidden,phase_fast as fast
import phase_sanity as sanity,phase_wire as wire,phase_trace,phase_path,phase_hold
R=Path(__file__).resolve().parents[1]
def builds():
    assert phase_path.PLUGIN==json.loads((R/'notes/tail_pht.json').read_bytes())
    assert phase_path.PLUGIN['source']==phase_trace.fingerprint()
    assert (R/'btphasegate.patch').read_bytes()==(R/'btdensegate.patch').read_bytes()+(R/'btphasejump.patch').read_bytes()
    assert (R/'btphaseboth.patch').read_bytes().endswith((R/'btphasejump.patch').read_bytes())
    for v in ['btphases','btphasegate','btphasejump','btphaseprice','btphaseboth']:
        sig=hashlib.sha256((R/(v+'.patch')).read_bytes()).hexdigest().encode()
        a=(R/'checks'/f'{v}-8-PASS.txt').read_bytes();b=(R/'checks'/f'{v}-32-FAIL.txt').read_bytes()
        assert b'All 243 tests passed' in a and sig in a and sig in b
        print(v,vd.compare((R/'checks'/f'{v}-32-diff.txt').read_bytes()))
def calibrate():
    for b in (8,32):
        scale=[];zero=[]
        for mod in (d.r,d.j):
            for t,x,z in mod.cases():
                q=x['params']
                if q['block']!=b or q['per']<q['L']:continue
                for k,r in enumerate(q['ranks'],1):
                    F,S,V=m.f.predict(q['k'],q['per'],q['L'],r)
                    line=z['base',k,'a']
                    scale.append((line[0]['cost']-4)/median(u['us'] for u in line))
                    if F==0:zero.append(median(u['us'] for u in z['base',k,'i'])/S)
        print('calibration',b,len(scale),median(scale),median(zero))
def decide(xs):
    check=0
    for t,x,z in xs:
        q=x['params']
        for tag,k,model,actual,costs,native,times in d.series([(t,x,z)]):
            if q['stage']=='edges':
                assert model is None and costs[0]==costs[2]==costs[3]
                continue
            assert model==actual
            F,S,V=model
            # One heap fetch and one residual equality. EXPLAIN rounds total to cents.
            for i in [2,3]:
                p=(2 if q['block']==8 else .9)*S+.25*(V-S)+(.015 if q['block']==8 else .005)*F*q['n']/len(x['aux']['leaves'])/(10 if i==3 else 1)
                assert abs(costs[i]-p-4.0125)<=.0051
                check+=1
    assert check==256
    for v in d.BINS:
        loss=[];prep=elapsed=use=0
        for t,x,z in xs:
            if x['params']['stage']!='regular':continue
            for k in range(1,9):
                times={a:median(u['us']for u in z[v,k,a]) for a in ('a','i')}
                rr=z[v,k,'native']
                path=rr[0]['path']
                loss.append((times[path]/min(times.values()),times[path]-min(times.values()),t,k,path))
                prep+=median(u['prep']for u in rr)
                elapsed+=median(u['us']for u in rr)
                use+=path=='i'
        print(v,'best incl tie, excess us, largest ratio, native us, planning us, I',sum(r[1]==0 for r in loss),sum(r[1] for r in loss),max(loss),elapsed,prep,use)
    tag,x,z=next(r for r in xs if r[0]=='decide-b32-k23-g1052-a370')
    for k in (7,8):
        print('boundary',tag,k,[(v,z[v,k,'i'][0]['cost'],median(u['us']for u in z[v,k,'i']),z[v,k,'native'][0]['path'])for v in d.BINS])
def negative(xs):
    arms=d.p.ARM[1:]
    for tag,x,z in xs:
        q=x['params'];n=q['m']
        for _,k,model,actual,costs,native,times in d.series([(tag,x,z)]):
            assert model==(0,n,n)
            assert actual==((n-2,1,n) if q['layout']=='early' else (0,n,n))
            assert costs[2]==costs[3] and costs[2]!=costs[0]
    for k in [5,6,7]:
        tt=[{a:median(u['us']for u in z['base',k,a])for a in arms}for tag,x,z in xs[-2:]]
        r={a:tuple(s[a]/min(s.values())for s in tt)for a in arms}
        cand=[(max(v),a,a,1)for a,v in r.items()]
        for a,b in itertools.combinations(arms,2):
            x0,x1=r[a];y0,y1=r[b]
            den=x0-x1-y0+y1
            if den:
                prob=(y1-y0)/den
                if 0<=prob<=1:cand.append((x0*prob+y0*(1-prob),a,b,prob))
        print('hidden 52',k,tt,'fixed',min(cand[:len(arms)]),'mixed',min(cand))
def measured(xs):
    return sum(len(row)for case in xs for row in case[2].values())
def main():
    builds()
    calibrate()
    m.main()
    plans=measured(list(phase_hold.cases()))+measured(list(phase_path.cases()))
    s=list(sanity.cases())
    assert len(s)==16 and sum(c for t,c,r in s)==8640 and sum(r for t,c,r in s)==2019024
    plans+=8640
    a=list(d.cases());b=list(hidden.cases());c=list(fast.cases());w=list(wire.cases())
    assert [len(g) for g in (a,b,c,w)]==[20,8,20,20]
    assert all((t,x['stats'],x['params']['sizes'])==(u,y['stats'],y['params']['sizes']) for (t,x,_),(u,y,_,_)in zip(a,w,strict=True))
    assert all(sum(k*cnt[v,'auto',k]for k in range(9))==0 for t,x,z,cnt in w[:16] for v in d.BINS)
    plans+=measured(a)+measured(b)
    calls=measured(c)+measured(w)
    d.report(a);decide(a);hidden.report(b);negative(b)
    fast.report(c);wire.report(w)
    assert (plans,calls)==(42720,74880)
    print('validated phase: 122 loads,',plans,'plans,',calls,'client calls')
if __name__=='__main__':main()
