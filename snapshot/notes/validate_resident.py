"""Replay all residency series from SQL, fingerprints, plans and cache masks."""
from collections import Counter,defaultdict
from pathlib import Path
from statistics import median
import math,sys,json
if __package__:
    from . import cache_core as c,cache_hold as h,cache_plugin as cp,cache_duel as d
    from . import resident_core as r,resident_plugin as rp,resident_new as n,resident_chain as chain,resident_equal as equal,validate_clock as stats
else:
    import cache_core as c,cache_hold as h,cache_plugin as cp,cache_duel as d
    import resident_core as r,resident_plugin as rp,resident_new as n,resident_chain as chain,resident_equal as equal,validate_clock as stats
def build():
    for name,p,meta in [('cache',cp,c.PLUGIN),('resident',rp,r.PLUGIN)]:
        assert json.loads(Path(__file__).with_name(name+'_plugin.json').read_text())==meta
        assert p.fingerprint()==meta['source']
    assert all(r.MODES[k]==v for k,v in rp.ROLES.items())
    assert all(c.MODES[k]==v for k,v in cp.ROLES.items())
def points(xs):
    for tag,x,m,z in xs:
        q=x['params']
        for k in q['keys']:
            for state in q['states']:
                arms={a:z[k,state,a]for a in q['arms']}
                yield tag,k,state,arms
def rows(xs):
    for t,k,j,v in points(xs):
        yield t,k,j,{a:c.pe(seq) for a,seq in v.items()}
def panel(xs,arms,expected):
    data=list(rows(xs))
    assert len(data)==expected
    for a in arms:
        pts=[(t,u['native'],u[a])for t,k,j,u in data]
        worst=max(data,key=lambda q:q[-1][a]/q[-1]['native'])
        print('arm',a,stats.compare(pts),'worse10',sum(y>1.10*x for t,x,y in pts),'worst',*worst[:3],worst[-1]['native'],worst[-1][a])
    for key in ('bulk','other'):
        print(key,[sum(u[a]for t,k,j,u in data if (k=='bulk')==(key=='bulk'))for a in arms])
    return data
def calibration():
    xs=list(c.cases())
    assert len(xs)==4
    for t,x,m,z in xs:
        if t.startswith('c08'):
            for j in ('cold','hot','index','fixed','except','heap'):
                print('replay',j,[(a,c.pe(z['empty',j,a]),z['empty',j,a][0]['reads'])for a in ['native','transfer','gate']])
    for t,x,z in d.cases():
        print('plain pair',t,[(j,c.pe(z[j,'native',0]),c.pe(z[j,'transfer',0]))for j in ('inside','outside')])
    xs=list(h.cases())
    assert len(xs)==8
    p_diff=[]
    for tag,k,j,q in points(xs):
        for i in range(len(q['native'])):
            u,v=q['native'][i],q['sham'][i]
            assert all(u[f]==v[f] for f in ('path','n','ix','cost','b','reads','filtered','recheck'))
            if u['plan_b']!=v['plan_b']:p_diff.append((tag,k,j,i,u['plan_b'],v['plan_b']))
    print('planning access exceptions',p_diff)
    assert p_diff==[('h03-b8-w384-k71-n21042-apart','needle','a',0,0,3)]
    prices=panel(xs,h.ARMS,288)
    assert sum(p['native']for t,k,j,p in prices)==868515
    assert sum(p['gate']for t,k,j,p in prices)==772769
    print('planning comparisons')
    delta=[]
    for a in ('native','sham'):
        vv=[stats.sp(z[a])for *_,z in points(xs)]
        print(a,len(vv),median(vv),sum(vv))
    for *_,z in points(xs):
        delta.append(stats.sp(z['sham'])-stats.sp(z['native']))
    print('deltas',median(delta),sum(delta),stats.pct(delta,.05),stats.pct(delta,.95))
    print('gate classes',Counter((z['native'][0]['path'],z['transfer'][0]['path'])for t,k,j,z in points(xs)))
def validate_reads(xs):
    total=Counter()
    extra=[]
    for tag,x,m,z in xs:
        for (k,state,a),rr in z.items():
            resident=m[k][c.CONFIG[state][0]]
            for u in rr:
                path=u['path']
                if path=='seq':
                    miss=resident.count('0')
                else:
                    name='joint'if len(u['ix'])==2 else path[-1]
                    miss=sum(b=='0'and y=='1'for b,y in zip(resident,m[k][name],strict=True))
                assert u['reads']>=miss,(tag,k,state,a,path,miss,u['reads'])
                if c.CONFIG[state][1:]==('1','1'):
                    if u['reads']!=miss:
                        doc=next(doc for l,doc in zip(x['labels'],x['parts'][0]['plans'])
                                 if l[:4]==[k,state,a,u['rep']])
                        child=doc['Plan']['Plans'][0]
                        assert child['Node Type']=='Bitmap Index Scan' and child['Shared Read Blocks']==3
                        extra.append((tag,k,state,a,path,u['rep'],miss,u['reads']))
                    else:total['exact']+=1
                else:total['floor']+=1
    print('reads compared to heap prediction',total,'exceptions',extra)
    assert extra==[('r07-b8-w908-k193-n28367-a','bulk','hot','guard','bi',0,0,3)]
def extension():
    pilots=list(r.cases());assert len(pilots)==4
    for tag,x,m,z in pilots:
        if tag.startswith('c08'):
            print('adversarial',[(a,c.pe(z['empty','fixed',a]))for a in r.ARMS])
    xs=list(n.cases());assert len(xs)==8
    validate_reads(xs)
    paneldata=panel(xs,r.ARMS,320)
    assert sum(p['edges'] for t,k,j,p in paneldata)==714954
    assert sum(p['native']for t,k,j,p in paneldata)==1290062
    print('cost by state',r.ARMS)
    for state in n.STATES:
        print(state, [sum(u[a]for t,k,j,u in paneldata if j==state)for a in r.ARMS])
    hist=Counter()
    for tag,k,j,q in points(xs):
        origins={u['trace']['reason']for u in q['edges']}
        assert len(origins)==1
        hist[next(iter(origins))]+=1
    print('routing',hist)
    for flag in sorted(hist):
        price=[(t,k,j,{a:c.pe(rr)for a,rr in q.items()})for t,k,j,q in points(xs) if q['edges'][0]['trace']['reason']==flag]
        print('origin',flag,[sum(u[a]for t,k,j,u in price)for a in r.ARMS])
    for a in ('edges','guard','both'):
        cases=[(t,x['subset'],x[a])for t,k,j,x in paneldata]
        print('against subset',a,stats.compare(cases))
    rows=[(t,k,j,q) for t,k,j,q in points(xs)if q['edges'][0]['trace']['reason']==3]
    print('target',len(rows),'accepted',sum(u['new']for t,k,j,q in rows for u in q['edges']),
          'max lookups',max(sum(map(len,u['trace']['samples']))for *_,q in rows for u in q['edges']))
    for t,x,z in equal.cases():
        def price(j,a):return c.pe(z[j,a,0])
        for j in ('outside','inside'):
            print('equal',t,j,[price(j,a)for a in r.ARMS],[(a,c.pe(z[j,a,1]+z[j,a,2]))for a in ('native','transfer')])
        if t.startswith('c10'):
            a=price('outside','native')/price('outside','transfer')
            b=price('inside','transfer')/price('inside','native')
            p=(a-1)/(a+b-2)
            assert a>1 and b>1 and math.isclose(1+(1-p)*(a-1),1+p*(b-1))
            print('minimax, two actions only',a,b,min(a,b),p,1+p*(b-1))
def fixed_horizon():
    if __package__:from . import resident_delay as replicate
    else:import resident_delay as replicate
    xs=list(chain.cases())
    assert len(xs)==8
    chain.report(xs)
    for stop in (1,8):
        rows=list(chain.series(xs,stop))
        assert len(rows)==32
        for a in chain.ARMS:
            vals=[(tag,x['native'],x[a])for tag,k,x in rows]
            bad=max(rows,key=lambda y:y[-1][a]/y[-1]['native'])
            print(stop,a,stats.compare(vals),'worst',bad[0][:3],bad[1],bad[2]['native'],bad[2][a])
    for a in ('gate','edges'):
        flips=Counter()
        for tag,x,z in xs:
            for (k,b,i),seq in z.items():
                if a==b:flips[tuple(u['path']for u in seq)]+=1
        print(a,'transitions',flips)
    delayed=list(replicate.cases())
    assert len(delayed)==8
    replicate.report(delayed)
    for stop in (1,8):
        trial=list(replicate.series(delayed,stop))
        assert len(trial)==32
        for a,b in [('native','gate'),('native','delayed'),('gate','delayed')]:
            print('replicate',stop,a,b,stats.compare([(tag,x[a],x[b])for tag,k,x in trial]))
if __name__=='__main__':
    build();calibration();extension()
    if '--partial'not in sys.argv:fixed_horizon()
    print('residency series checked')
