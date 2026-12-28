"""Replay paired plans, refit both frozen models, validate choices, evaluate real time."""
import random,json,math,sys
from collections import Counter,defaultdict
from statistics import median
from pathlib import Path
if __package__:
    from . import clock_train as s,clock_hold as h,clock_patch as p,clock_model as w,clock_plugin as plug,clock_cold as cold,clock_sem as sem
else:
    import clock_train as s,clock_hold as h,clock_patch as p,clock_model as w,clock_plugin as plug,clock_cold as cold,clock_sem as sem
def latency(r):
    return median(round(q['prep']+q['us'])for q in r)
def se(r):
    return median(round(q['us'])for q in r)
def sp(r):
    return median(round(q['prep'])for q in r)
def pct(v,q):return sorted(v)[math.ceil(len(v)*q)-1]
def compare(rows):
    # Table-level resampling, keeping parameters and memory levels together.
    d=defaultdict(lambda:[0,0]);ratios=[]
    for tag,a,b in rows:
        d[tag][0]+=a;d[tag][1]+=b;ratios.append(b/a)
    def ratio(pts):return sum(x[1] for x in pts)/sum(x[0]for x in pts)
    rng=random.Random(895101)
    xy=list(d.values())
    boot=[ratio(rng.choices(xy,k=len(xy))) for _ in range(5000)]
    drop=[ratio(xy[:i]+xy[i+1:]) for i in range(len(xy))]
    return [len(rows),sum(x[0]for x in xy),sum(x[1]for x in xy),sum(y<x for x,y in xy),len(xy),
            *[round(y,4)for y in (ratio(xy),pct(boot,.025),pct(boot,.975),min(drop),max(drop),median(ratios),pct(ratios,.95),max(ratios))]]
def physical():
    xs=list(p.cases());p.report(xs);assert len(xs)==17
    for v in p.NAMES[1:]:
        def f(allow):
            return [(tag,se(rr['base']),se(rr[v])) for tag,x,m,k,a,rr in p.pairs(xs)if a in allow]
        for arms in (['ba','bi','ai','ia'],['a','i','seq']):
            print('paired',v,arms,compare(f(arms)))
def restart():
    flips=0;flips2=0
    for tag,x,z in cold.cases():
        def groups(a):return z[a,0],z[a,1]+z[a,2]+z[a,3]
        def winner(i,func):return min(s.c.CTRL,key=lambda a:func(groups(a)[i]))
        flips+=winner(0,se)!=winner(1,se)
        flips2+=winner(0,latency)!=winner(1,latency)
        print('restart',tag,winner(0,se),winner(1,se),winner(0,latency),winner(1,latency),
              [(a,[(se(q),sp(q),latency(q))for q in groups(a)])for a in ('a','ai')])
    print('flips',flips,flips2)
    assert flips==5
def replay():
    assert plug.fingerprint()==h.PLUGIN['source']
    assert json.loads(Path(__file__).with_name('clock_plugin.json').read_text())==h.PLUGIN
    assert {a:h.ARMS.index(a)for a in h.ROLES}==plug.ROLES
    fit=w.rates()
    fitted=w.fit()
    assert fitted['features']==fit['features'] and fit['count']==fitted['count']==202
    for mode in ('plan','trace'):
        assert all(math.isclose(x,y,abs_tol=1e-10,rel_tol=1e-9)for x,y in zip(fitted[mode],fit[mode],strict=True))
    data=list(s.cases())
    assert len(data)==29
    assert all(r['reads']==0 for _,_,q in data for seq in q.values()for r in seq)
    w.report(list(w.scenarios(data)),fit)
    del data
    by={v:[] for v in h.NAMES};diff=Counter()
    for tag,x,Z in h.cases():
        for v in h.NAMES:
            z=Z[v]
            for (m,k,a),rr in z.items():
                assert all(not q['reads']for q in rr)
                assert all(rr[0][f]==Z['base'][m,k,a][0][f]for f in
                           ('path','b','plan_b','n','cost','ix','exact','lossy','recheck','filtered','search','index_rows'))
            for r in w.scenarios([(tag,x,z)]):
                m,k=r['m'],r['k']
                obs={a:z[m,k,a]for a in h.ARMS}
                for a in h.ROLES:
                    expected=w.choose(r,fit,a)
                    if obs[a][0]['path']!=expected:
                        diff[v,a]+=1;print('mismatch',tag,v,m,k,a,r['inputs'],obs[a][0]['path'],expected)
                r.update(obs=obs)
                by[v].append(r)
    print('mismatches',diff)
    assert not diff
    for v,rows in by.items():
        assert len(rows)==144
        print(v);w.report(rows,fit)
        for a in ('native',*h.ROLES):
            def values(f):return [f(r['obs'][a])for r in rows]
            y=values(latency);native=[latency(r['obs']['native'])for r in rows]
            ratios=[yy/nn for yy,nn in zip(y,native)]
            worst=max(rows,key=lambda r:latency(r['obs'][a])/latency(r['obs']['native']))
            z=worst['obs']
            print(v,a,'prep,exec',sum(values(sp)),sum(values(se)),compare([(r['tag'],n,t)for r,n,t in zip(rows,native,y)]))
            print('W/L +10%',sum(t<1 for t in ratios),sum(t>1 for t in ratios),sum(t>1.10 for t in ratios),
                  'worst',worst['tag'],worst['m'],worst['k'],[(z[b][0]['path'],sp(z[b]),se(z[b]),latency(z[b]))for b in ('native',a)])
    for name,ctrl in [('bitmap',('ba','bi','ai','ia')),('control',('a','i','seq')),('native',['native'])]:
        items=[(l['tag'],se(l['obs'][a]),se(r['obs'][a])) for l,r in zip(*by.values(),strict=True)for a in ctrl]
        print('unseen',name,compare(items))
    for k in ('blend','bulk','empty','needle','only_a','only_i'):
        rows=[r for r in by['base']if r['k']==k]
        print(k,[(a,sum(latency(r['obs'][a])for r in rows))for a in ('native',*h.ROLES)])
    return by
def extra():
    if __package__:
        from . import clock_width as q,clock_shift as g,clock_dry as d
    else:
        import clock_width as q,clock_shift as g,clock_dry as d
    root=Path(__file__).resolve().parents[1]
    for v in ('btbatch','btpack'):
        assert (root/'checks'/(v+'-32-diff.txt')).read_bytes()==(root/'checks/base-32-diff.txt').read_bytes()
        assert b'All 243 tests passed' in (root/'checks'/(v+'-8-PASS.txt')).read_bytes()
    c=Counter()
    for tag,x,z in g.cases():
        for (_,_,_,_,step,_),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            c[step==0,doc['Planning']['Shared Read Blocks']>0]+=1
    assert c=={(True,True):432,(False,False):1296}
    print('planning hits before priming',c)
    rows=list(g.points())
    costs=tuple(map(sum,zip(*(q[3]for q in rows))))
    assert costs==(114124,75429,306544,494936)
    worst=max(rows,key=lambda y:y[3][3]/y[3][2])
    assert worst[3]==(638,501,1294,16513)
    for a,b,cold,other in (costs,worst[3]):
        assert a>b and other>cold
        print('break even',(a-b)/(a-b+other-cold))
    g.report()
    tot,vals=d.report()
    assert len(vals)==24
    prices=[];obs=[]
    for tag,x,z in q.cases():
        cv=w.covariates(x)
        assert len(set(cv.values()))==1
        for group in range(1,5):
            assert z[group,'i'][0]['b']==z[group,'solo'][0]['b']
            pred={a:w.proxy(a,cv[16384,group])for a in s.c.CTRL}
            result=w.choose(dict(plan=pred),w.rates(),'transfer')
            assert result==z[group,'transfer'][0]['path']
        if tag.startswith('w32-3000'):
            prices.append({a:se(z[1,a])for a in s.c.CTRL})
            obs.append((cv[16384,1],z[1,'a'][0]['b'],z[1,'i'][0]['b']))
    assert obs[0]==obs[1]
    assert all(r[a]>=r['a']for r in prices for a in s.c.CTRL if a!='i')
    r,l=prices
    A=r['a']/r['i'];I=l['i']/l['a']
    assert 1<A<I
    prob=(I-1)/(A+I-2)
    assert math.isclose(1+prob*(A-1),1+(1-prob)*(I-1))
    print('width twins',obs[0],prices,'pure,p(a),mixed',A,prob,1+prob*(A-1))
if __name__=='__main__':
    physical();restart();replay();sem.verify();extra()
    print('all clock series checked')
