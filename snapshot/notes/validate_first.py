"""Replay the PostgreSQL first-leaf experiments and check cost plus measured buffer deltas."""
from pathlib import Path
from statistics import median
import hashlib
import first_plan as f,first_audit as a,first_wire as w,first_extra as e,first_cube as c
import first_model as m
import first_counts as probes
R=Path(__file__).resolve().parents[1]
def builds():
    for v in ['btfirstpeek','btfirstboth','btfirstmax','btfirstmeter']:
        sig=hashlib.sha256((R/(v+'.patch')).read_bytes()).hexdigest().encode()
        ok=(R/'checks'/f'{v}-8-PASS.txt').read_bytes()
        bad=(R/'checks'/f'{v}-32-FAIL.txt').read_bytes()
        assert b'All 243 tests passed' in ok and sig in ok and sig in bad
        assert (R/'checks'/f'{v}-32-diff.txt').read_bytes()==(R/'checks/base-32-diff.txt').read_bytes()
    assert (R/'btfirstboth.patch').read_bytes().endswith((R/'btphasejump.patch').read_bytes())
def regular(xs,ws):
    assert len(xs)==len(ws)==32
    for (tag,x,z),(t,y,_,_)in zip(xs,ws,strict=True):
        assert (tag,x['stats'],x['params']['sizes'])==(t,y['stats'],y['params']['sizes'])
    for stage,n,count,changes in [('hidden',64,64,[7,3]),('sparse',64,0,[0,0]),('first_unseen',128,63,[0,0])]:
        sub=[r for r in xs if r[1]['params']['stage']==stage]
        rows=a.check(sub)
        assert len(rows)==n and all(r['advanced']==r['actual'] for r in rows)
        assert sum(r['read']for r in rows)==count
        assert sum(r['gap']>1 for r in rows)==(56 if stage=='first_unseen'else 0)
        pairs=[('btphaseprice','btfirstpeek'),('btphaseboth','btfirstboth')]
        for (u,v),diff in zip(pairs,changes):
            assert sum(z[v,k,'native'][0]['path']!=z[u,k,'native'][0]['path']for t,x,z in sub for k in range(1,9))==diff
            assert sum(median(y['plan_b']for y in z[v,k,'native'])-median(y['plan_b']for y in z[u,k,'native'])for t,x,z in sub for k in range(1,9))==count
        if stage=='sparse':
            for t,x,z in sub:
                q=x['params'];L=q['L'];n=q['m']
                for k in range(1,9):
                    u=z['btmeter',k,'i'][0]
                    assert (u['forced2'],u['search'],u['pages'],u['b'])==(n*(L if q['layout']=='wide'else 2),2*n+1,4*n+1,6*n+3)
    f.report(xs[:16])
    w.report(ws)
    assert all(not sum(row[v,'auto',k]*k for _,_,_,row in ws for k in range(9))for v in f.BINS)
    for stage in ['hidden','sparse','first_unseen',None]:
        sel=[r for r in ws if stage is None or r[1]['params']['stage']==stage]
        for mode in ('force_custom_plan','auto'):
            series=w.u.table(sel,mode,names=f.BINS)
            print('relative to stock',stage,mode,w.u.compare(series,'base','btphaseboth'),w.u.compare(series,'base','btfirstboth')[2])
def extra(xs):
    assert len(xs)==12
    e.report(xs)
    for tag,x,z in xs:
        q=x['params'];aux=x['aux'];data=aux['leaves']
        L=q['L'];n=q['m']
        for k in range(1,9):
            b=z['btmeter',k,'i'][0]
            actual=(b['forced2'],b['search'],b['pages'],b['b'])
            if q['stage']=='single':
                assert actual==(n*L*int(q['layout']=='wide'),2*n+1,4*n+1,6*n+3)
            else:
                many=q['layout']=='many';g=q['gap']
                S=1+g if many else n
                assert actual==((n-2-g)*L*int(many),S,n,S+n+1)
                piv=[(t,y or None) for t,y,*_ in data[1:]]
                expect=m.predict(piv,aux['firstleaf'],f.s.r.p.ID+43*k,[L]*n)
                assert (expect is None if g else expect==actual[:3])
                assert (z['base',k,'i'][0]['cost']==z['btfirstpeek',k,'i'][0]['cost'])==bool(g)
def measures(xs):
    return sum(len(row) for item in xs for row in item[2].values())
def main():
    builds()
    xs=list(f.cases());ws=list(w.cases());extras=list(e.cases());cube=list(c.cases())
    regular(xs,ws)
    extra(extras)
    assert sorted(x['params']['mask']for _,x,_ in cube)==list(range(64))
    c.report(cube)
    assert m.mass_pair([0]*20,1051)[1]==m.mass_pair([1]*20,1051)[1]
    counters=list(probes.cases())
    assert len(counters)==18
    print('measured positions, lines, endpoint ids',[(t,r)for t,_,_,r in counters])
    measured=measures(xs)+measures(extras)+measures(cube)+sum(len(rows)for t,x,rows,q in counters)
    calls=measures(ws)
    assert (measured,calls)==(68448,64512)
    print('first: 158 loads, measured plans',measured,'calls',calls)
if __name__=='__main__':main()
