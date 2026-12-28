"""Recompute the pivot fraction, extra index charge and cross-plan comparisons."""
from collections import Counter
from math import ceil,isclose
import sys
if __package__:
    from . import pivot_sweep as sw,pivot_transfer as tr,pivot_mvcc as mv,pivot_pair as pp,joint_test as jt,joint_cap as cap
else:
    import pivot_sweep as sw,pivot_transfer as tr,pivot_mvcc as mv,pivot_pair as pp,joint_test as jt,joint_cap as cap
def verify(x,r):
    assert r['arm']=='native'
    price=0
    tbl={y['relname']:y for y in x['physical']}
    N=tbl['t']['reltuples']
    seen=0
    for oid,n,runs,end,b,q,s,col,scale,levels,checks,gaps,mass,fee in r['trace']:
        idx=tbl['t_by_id'if col else 't_a']
        pages=idx['bytes']//(1024*x['params']['block'])
        price+=b
        assert checks<=levels*13 and mass>=0 and mass<=1
        if n>ceil(q):
            assert isclose(s,min(1,max(mass,n*scale/N)),rel_tol=1e-8),(x['params']['tag'],N,r)
            assert end or scale==1
            if gaps and r['v']!='bmpivot':
                leaves=max(gaps+1,mass*pages)
                old=max(1,ceil(q*pages/N))
                want=max(0,leaves-old)+.005*max(0,s*N-q)
                assert abs(fee-want)<1e-5,(x['params']['tag'],N,pages,want,fee,r)
                seen+=1
                continue
        elif not col or n>1:assert s==0
        assert fee==0
    assert price<=r['plan_b']
    return seen
def validate(rows):
    count=Counter()
    for tag,x,z in rows:
        for (v,m,k,a),r in z.items():
            if a!='native' or v not in sw.NAMES+jt.NAMES+cap.NAMES:continue
            count['calls']+=1
            count['traces']+=len(r['trace'])
            count['charged']+=verify(x,r)
    print(dict(count))
def checkpair():
    for n,l,r,vm in pp.cases():
        for z in (l,r):
            row=z['bmcharge','native']
            assert row['b']==row['best'] and row['plan_b']==6
            assert len(row['trace'])==2 and all(u[1]==261 and u[3]==0 for u in row['trace'])
            assert all(i[1:13]==j[1:13]for i,j in zip(row['trace'],z['bmpivot','native']['trace'],strict=True))
    print('10/10 minimum B on fixed pairs')
def compare(rows):
    for group in ('pair','suffix','drift','layout','plus','swap','repeat','fresh','stale','transfer'):
        for m in (64,16384):
            rs=[r for tag,x,z in rows for (v,mem,k,a),r in z.items()if a=='native' and mem==m
                and (group==r['suite'] or group=='transfer'and r['suite']in ('even','hide','skew') and r['k']=='Q')]
            if not rs:continue
            print(group,m,len(rs),sum(bool(r['joint']) for r in rs),
                  sum(r['before']['total_b']for r in rs),sum(r['total_b'] for r in rs),
                  sum(r['b']<r['before']['b'] for r in rs),sum(r['b']>r['before']['b']for r in rs),
                  max((sw.h.Fraction(r['b'],r['best']),r['tag'],r['k'])for r in rs))
if __name__=='__main__':
    checkpair()
    for mod in (sw,tr,mv):validate(mod.cases())
    if '--before'not in sys.argv:
        rows=list(jt.cases())
        validate(rows)
        compare(rows)
        capped=list(cap.cases())
        validate(capped)
        compare(capped)
        controls={(tag,m,k):r for tag,x,z in sw.b.cases() for (v,m,k,a),r in z.items() if v=='base'and a=='native'}
        for key in ('base','before','uncapped','capped'):
            rs=[]
            for tag,x,z in capped:
                if x['params']['suite'] not in ('stale','fresh'):continue
                for (v,m,k,a),r in z.items():
                    if a=='native':rs.append(controls[tag,m,k]if key=='base'else r if key=='capped'else r[key])
            assert len(rs)==224
            print('skew',key,len(rs),sum(r['total_b']for r in rs),sum(r['plan_b']for r in rs),
                  max((sw.h.Fraction(r['b'],r['best']),r['tag'],r['k'])for r in rs))
