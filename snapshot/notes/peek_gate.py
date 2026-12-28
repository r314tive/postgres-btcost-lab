"""Lazy positive text signal and an opposing-prefix veto. Explicit adversarial placement."""
from fractions import Fraction
import sys
if __package__:
    from . import peek_fee as pf
else:
    import peek_fee as pf
t,pt,pp=pf.t,pf.pt,pf.pp
NAMES=['base','peekgate']
def jobs():
    for tag,p in pf.jobs():
        yield tag,dict(p,order=NAMES if p['order'][0]=='base' else NAMES[::-1])
    for b,w,k,n in [(8,96,24,6000),(8,280,45,4500),(32,700,110,4000),(8,1000,225,4500)]:
        for i,group in enumerate(('two','middle','mixed')):
            tag=f'b{b}-w{w}-k{k}-n{n}-{group}'
            yield tag,dict(tag=tag,block=b,k=k,width=w,n=n,group=group,shape=group,order=NAMES[::1 if i%2 else -1])
def render(p):
    if p['group'] not in ('two','middle','mixed'):return pf.render(p)
    w,k,n=p['width'],p['k'],p['n']
    b=15001+n
    sql=pp.shape_fixture(dict(p,shape='uniform')).split(f'INSERT INTO t SELECT {b},')[0]
    group=p['group']
    ident=f'CASE WHEN i<{b+2} THEN {b} ELSE i END' if group=='two' else str(b)
    prefix=f'2+(i-1)%{k//3}'
    if group=='two':prefix='1'
    if group=='mixed':prefix=f'CASE WHEN i={b} THEN 1 ELSE 2+(i-1)%{k-1} END'
    sql+=rf"""INSERT INTO t SELECT {ident},{prefix},rpad(lpad(i::text,6,'0'),{w},'q'),repeat('x',980) FROM generate_series({b},{b+n-1}) i;
VACUUM t;
SELECT 1 / ((count(*)={2 if group=='two'else n})::int) AS verified FROM t WHERE id={b} \gset
"""
    return sql,*pt.main(p,pt.keys(p),{})
def cases():
    for tag,x in t.cases('peek_gate',jobs,render):
        refs,auto=pt.summary(x)
        for r in list(refs.values())+[r for seq in auto.values() for r in seq]:
            tr=r['trace']
            if tr:
                assert len(tr)==1 and len(tr[0])==8,(tag,tr)
                oid,n,runs,end,b,q,fee,veto=map(float,tr[0])
                assert 0<=runs<=n and 0<=b<=r['plan_b']
                assert not fee or (n>1 and 0<=veto<=1)
        yield tag,x,refs,auto
def audit():
    xs=list(cases())
    for tag,x,refs,auto in xs:
        r=refs['peekgate','custom','C']
        print(tag,r['path'],r['b'],r['best'],r['plan_b'],r['trace'])
    for k in ('twins','new','uniform','avoid','block','fresh','two','middle','mixed'):
        print(k)
        pt.totals([row for row in xs if row[1]['params']['group']==k],NAMES)
if __name__=='__main__':
    if '--guest' in sys.argv:pt.guest(jobs,render)
    else:audit()
