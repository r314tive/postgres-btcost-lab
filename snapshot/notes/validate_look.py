"""Independent accounting of probe cost, aliases and uninstrumented server timers."""
from collections import Counter
from fractions import Fraction
from statistics import median
import math
if __package__:
    from . import peek_gate as g,peek_speed as speed
else:
    import peek_gate as g,peek_speed as speed
pp,pf=g.pp,g.pf
def physical(x):
    return [{k:v for k,v in r.items()if k not in ('relfilenode','relallvisible')}for r in x['physical']]
def paired(x,y,a,b):
    assert x['stats']==y['stats'] and x['setup']==y['setup'] and physical(x)==physical(y)
    for (v,arm,k),r in a.items():
        if v!='base':continue
        z=b[v,arm,k]
        assert (r['b'],r['path'],r['n'])==(z['b'],z['path'],z['n'])
def verify(xs):
    count=Counter()
    for tag,x,refs,auto in xs:
        N=next(z['reltuples']for z in x['physical']if z['relname']=='t')
        D=next(z['n_distinct'] for z in x['stats'] if z['attname']=='tenant_id')
        if D<0:D*= -N
        for r in list(refs.values())+[r for seq in auto.values()for r in seq]:
            tr=r['trace'];v=r['v']
            if r['chosen']!='custom' or v=='base':
                assert not tr
                continue
            assert len(tr)==dict(peek=2,peekboth=4,peekfix=2,peekfee=2,peekgate=1)[v],(tag,v,tr)
            assert sum(int(s[4])for s in tr)==r['plan_b'],(tag,v,tr,r)
            for s in tr:
                count[v]+=1
                oid,n,h,end,io,q,fee=map(float,s[:7])
                assert 0<=h<=n and q>=1 and end in (0,1)
                k=1
                if v in ('peekboth','peekfix','peekfee') and n>1 and int(s[7]) and v!='peekboth':
                    k=min(D,max(1,N/n))
                if v!='peek' and n>1 and not end and N>n*k:
                    k*=math.sqrt(N/(n*k))
                if len(s)==9:assert math.isclose(k,float(s[8]),rel_tol=1e-8),(tag,v,s,k,D)
                charge=4*max(0,h*k-q)+.015*max(0,n*k-q)
                if v=='peekgate' and int(s[7])not in (0,1):charge=0
                assert math.isclose(fee,charge,rel_tol=1e-7,abs_tol=1e-5),(tag,v,s,charge)
    return count
def report(label,rows):
    print(label,len(rows),*[sum(r[key]for r in rows) for key in ('b','plan_b','total_b','best')],
          sum(r['chosen']=='generic'for r in rows),max(r['ratio']for r in rows),max(r['all_ratio']for r in rows))
def audit():
    dual=list(pp.pd.cases());pin=list(pp.cases());fee=list(pf.cases());gate=list(g.cases())
    print('traces',verify(dual+pin+fee+gate))
    for (tag,x,refs,auto),(tt,y,rr,aa) in zip(dual,pin):
        assert tag==tt
        paired(x,y,refs,rr)
    for (tag,x,refs,auto),(tt,y,rr,aa) in zip(fee,gate):
        assert tag==tt
        paired(x,y,refs,rr)
    for v,xs in [('base',dual),('peek',dual),('peekboth',dual),('peekfix',pin[:len(dual)])]:
        rs=[r for tag,x,refs,auto in xs for (w,arm,k),r in refs.items() if w==v and arm=='custom']
        report(v,rs)
    for v,xs in [('base',fee),('peekfix',fee),('peekfee',fee),('peekgate',gate[:len(fee)])]:
        report(v+' custom',[r for tag,x,refs,auto in xs for (w,arm,k),r in refs.items() if w==v and arm=='custom'])
        for name in ('all','cold','duo','tail','prefix','cross'):
            rs=[r for tag,x,refs,auto in xs for (w,arm),seq in auto.items()if w==v and name in ('all',arm) for r in seq]
            report(v+' '+name,rs)
    for tag,x,refs,auto in gate:
        if tag=='b32-w700-k110-n4000-middle':
            a,b=(refs['peekgate','custom',k]for k in 'XC')
            assert a['trace']==b['trace'] and a['trace'][0][-1]=='0'
            assert [refs['base',arm,k]['b']for k in 'XC'for arm in ('key','id')]==[226,22,226,4021]
            u=Fraction(226,22);v=Fraction(4021,226)
            print('alias',a['trace'],'pure',min(u,v),'mixed',1+(u-1)*(v-1)/(u+v-2))
    ts=list(speed.cases())
    for tag,ys in ts:
        ctr=[sum(median(ys[v,'auto',name]) for name in speed.seqs({}))for v in g.NAMES]
        print(tag,*ctr)
    for keep in (True,False):
        for v in g.NAMES:
            vals=[median(ys[v,'auto',name])for tag,ys in ts if keep or tag!='b8-w320-k1-n18000' for name in speed.seqs({})]
            print('timers',v,len(vals),sum(vals))
if __name__=='__main__':audit()
