"""Recompute the factorial, negative controls and held-out rank and alignment checks."""
from statistics import median
from pathlib import Path
import hashlib
import validate_density as vd
import jointleaf_plan as p,jointleaf_wire as w,jointleaf_mix as m
import jointleaf_other as c,jointleaf_otherplans as cp,jointleaf_twins as twin
import jointleaf_edge as edge,jointleaf_fill as fill,jointleaf_model as model
import jointleaf_rank as rank,jointleaf_jump as jump,jointleaf_sanity as test
import jointleaf_speed as speed,jointleaf_phase as phase,jointleaf_period as period
R=Path(__file__).resolve().parents[1]
def builds():
    for suffix in ('gate','price'):
        assert (R/f'btjoint{suffix}.patch').read_bytes()==(R/f'btdense{suffix}.patch').read_bytes()+(R/'btleafline.patch').read_bytes()
    for v in ['btjointprice','btjointgate','btleafdual']:
        sig=hashlib.sha256((R/(v+'.patch')).read_bytes()).hexdigest().encode()
        a=(R/'checks'/f'{v}-8-PASS.txt').read_bytes();b=(R/'checks'/f'{v}-32-FAIL.txt').read_bytes()
        assert b'All 243 tests passed' in a and sig in a and sig in b
        print(v,vd.compare((R/'checks'/f'{v}-32-diff.txt').read_bytes()))
def main():
    builds()
    loads=plans=wire=0
    assert abs(model.fit(list(model.group('scan')))-fill.BETA)<1.e-12
    for mod,count in [(p,16),(w,16),(c,4),(cp,4),(twin,30),(edge,8),(m,16),(fill,28),
                      (rank,16),(jump,10),(test,8),(speed,18),(phase,18),(period,15)]:
        xs=list(mod.cases())
        assert len(xs)==count,(mod.__name__,len(xs))
        loads+=len(xs)
        if mod==cp:plans+=sum(len(s['plans'])for t,x in xs for s in x['parts'])
        elif mod==test:
            assert sum(a for _,a,b in xs)==2880 and sum(b for _,a,b in xs)==673008
            plans+=2880
        else:
            n=sum(len(rr)for _,_,z,*_ in xs for rr in z.values())
            if mod in (w,c,m,speed):wire+=n
            else:plans+=n
        if mod==p:p.report(xs)
        if mod==w:
            w.report(xs)
            for b in (0,1,None):
                a=w.table(xs,order=b)
                result=w.compare(a,'btleafline','btjointprice')
                assert result[2]>0 and (b is not None or (result[2]>=3 and result[4][0]<=1.1))
                print('primary',b,result)
            for v in w.NAMES[-3::2]:
                best=max(a,key=lambda t:a[t]['btleafline']-a[t][v])
                print('without largest saving',best,v,w.compare({t:r for t,r in a.items()if t!=best},'btleafline',v))
        if mod==c:
            for rr in c.totals(xs):
                if rr[2:4]==('all',None):print(rr)
        if mod==m:m.report(xs)
        if mod==fill:fill.report(list(fill.series(xs)))
        if mod==twin:
            for t,x,z in xs:
                q=x['params'];n=q['m']
                j={'early':0,'middle':n//2,'late':n-1}[q['layout']]
                for k in range(1,9):
                    u=z['btmeter',k,'i'][0]
                    assert u['forced2']==q['L']*max(0,n-j-2),(t,k,u['forced2'])
        if mod==edge:edge.report(xs)
        if mod==rank:
            row=next(z for t,x,z in xs if t=='rank-b32-k42-rows1052')
            for k,s,f,b,us in [(7,42,0,85,53),(8,1,43091,45,341)]:
                u=row['btmeter',k,'i'][0]
                assert (u['search'],u['forced2'],u['b'],median(v['us']for v in row['base',k,'i']))==(s,f,b,us)
        if mod==jump:jump.report(xs)
        if mod==speed:speed.report(xs)
        if mod==phase:
            data=list(phase.series(xs))
            assert len(data)==144 and sum(f==v for t,l,r,v,f,*_ in data)==140
            phase.report(xs)
        if mod==period:
            rows=list(period.series(xs))
            print('period N, old exact, new exact',len(rows),sum(o==f for t,r,o,n,f in rows),sum(n==f for t,r,o,n,f in rows))
    print('jointleaf validated, loads/plans/client calls',loads,plans,wire)
    assert (loads,plans,wire)==(207,106192,170112)
if __name__=='__main__':main()
