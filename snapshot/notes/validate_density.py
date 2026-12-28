"""Independent replay of the density experiments using archived raw plans."""
from pathlib import Path
from statistics import median
from fractions import Fraction
from collections import Counter
import json,sys,hashlib
import density_scan as ds,density_pairs as dp,density_twins as twin,density_meter as meter
import density_fit as fit,density_eval as ev,density_minimax as mm,density_wire as client
import density_amrun as am,density_sanity as test,density_leafwire as leaf
import density_repeat as rep,density_plancheck as pc
R=Path(__file__).resolve().parents[1]
def compare(log):
    # Test output has two orderings within the indirect_toast diff context.
    def delta(s):
        r=Counter()
        file=None
        for line in s.splitlines():
            if line.startswith(b'diff '):file=line
            if line[:1]in [b'+',b'-']:r[file,line]+=1
        return r
    base=(R/'checks/base-32-diff.txt').read_bytes()
    assert delta(log)==delta(base)
    if base!=log:
        key=b'/expected/indirect_toast.out'
        def other(x):return [z for z in x.split(b'\ndiff -U3 ')if key not in z]
        assert other(log)==other(base)
    return 'same' if base==log else 'indirect_toast context'
def checks():
    assert ds.PLUGIN==json.loads((R/'notes/tail_dm.json').read_bytes())
    assert ds.PLUGIN['source']==meter.fingerprint()and meter.NAMES==ds.COUNTERS
    for v in ['btmeter','btdensegate','btdenseprice','btleafline','btleafhint']:
        sig=hashlib.sha256((R/(v+'.patch')).read_bytes()).hexdigest().encode()
        a=(R/'checks'/f'{v}-8-PASS.txt').read_bytes();b=(R/'checks'/f'{v}-32-FAIL.txt').read_bytes()
        assert b'All 243 tests passed' in a and sig in a and sig in b
        print(v,compare((R/'checks'/f'{v}-32-diff.txt').read_bytes()))
def main():
    checks()
    loads,plans,wire=0,0,0
    for mod,count in [(ds,16),(dp,10),(twin,12),(ev,50),(client,20),(test,8),(am,38),(leaf,16),(rep,8),(pc,8)]:
        xs=list(mod.cases());assert len(xs)==count
        loads+=count
        if mod==test:
            assert sum(a for _,a,b in xs)==4320 and sum(b for _,a,b in xs)==1009512
            plans+=4320
        else:
            n=sum(len(rr)for _,_,z,*_ in xs for rr in z.values())
            if mod in (client,leaf,rep):wire+=n
            else:plans+=n
        if mod==ds:
            t,x,z=next(r for r in xs if r[0]=='fresh-b32-k163-w120-mixed')
            u=z['btmeter','i',2][0]
            assert ds.shape(x)==(48,21,19,19,19969)
            assert [u[k]for k in ('b','search','pages','check','tests','forced2')]==[25,2,22,21214,21225,19969]
            assert fit.train()==(32,1855,918,(1.,922.,224,6))
        if mod==dp:
            for a,b in zip(xs[::2],xs[1::2]):
                assert ds.shape(a[1])==ds.shape(b[1])
                assert a[2]['btmeter','i',2][0]['forced2']==b[2]['btmeter','i',2][0]['forced2']
        if mod==twin:
            for t,x,z in xs:
                if x['params']['layout']not in ('early','late','middle'):continue
                L=x['params']['L'];m=x['params']['m']
                j={'early':0,'late':m-1,'middle':m//2}[x['params']['layout']]
                for k in range(1,9):
                    u=z['btmeter','i',k][0]
                    assert u['search']==min(m+1,2+j)
                    assert u['forced2']==L*max(0,m-2-j)
        if mod==ev:
            rows,fix,mix=mm.solve(xs,32,6)
            assert fix==(Fraction(93,43),'a') and mix==(Fraction(2753,1703),'a','bi',Fraction(903,1703))
            assert sum(x['aux']['leaves']is None for _,x,_ in xs)==3
            ev.report(xs)
        if mod==client:
            rr=list(client.totals(xs))
            for row in rr:
                if row[0]=='auto':
                    assert row[2]>row[3]
                    if row[1]is True:assert row[5][0]<=1.1
                print(*row)
        if mod==am:
            for v in am.NAMES:
                print(v,sum(median(u['us']for u in z[v,k])for _,_,z in xs for k in range(1,9)))
        if mod==leaf:leaf.report(xs)
        if mod==rep:
            for row in client.totals(xs,rep.NAMES):print('repeat',*row)
        if mod==pc:print('generic paths',[(tag,z['base',1][0]['path'])for tag,x,z in xs])
    print('density validated, loads/plans/client calls',loads,plans,wire)
    assert (loads,plans,wire)==(186,57648,41088)
if __name__=='__main__':main()
