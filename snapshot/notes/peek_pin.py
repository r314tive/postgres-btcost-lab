"""Pin one leading prefix using a catalog value. Attempt deliberate distribution shifts."""
import sys
if __package__:
    from . import peek_dual as pd
else:
    import peek_dual as pd
pt,t=pd.pt,pd.t
NAMES=['base','peekfix']
def jobs():
    for tag,p in pd.jobs():
        yield tag,dict(p,order=NAMES[::1 if p['order'][0]=='base'else -1])
    for b,w,k,n in [(8,96,24,6000),(8,280,45,4500),(32,700,110,4000),(8,1000,225,4500)]:
        for i,shape in enumerate(('uniform','avoid','block','thin')):
            tag=f'b{b}-w{w}-k{k}-n{n}-{shape}'
            yield tag,dict(tag=tag,block=b,k=k,width=w,n=n,group='shift',shape=shape,order=NAMES[::1 if i%2 else -1])
def shape_fixture(p):
    # Make tenant 1 the unique most frequent stored prefix in the old rows.
    # In 'avoid', the new id group has no entries under that prefix.
    w,k,n=p['width'],p['k'],p['n']
    a=15001;b=a+n
    orig=pt.fixture(dict(p,shape='uniform')).split('ANALYZE t;')[0]
    orig=orig.replace(f'1+(i-1)%{k}',f'CASE WHEN i<=6000 THEN 1 ELSE 2+(i-1)%{k-1} END')
    tenant=f'1+(i-1)%{k}';first=tenant
    if p['shape']=='avoid':tenant=f'2+(i-1)%{k-1}'
    if p['shape']=='block':tenant=f'2+((i-{b})*{k-1}/{n})'
    if p['shape']=='thin':tenant=f'CASE WHEN i<{b+2} THEN 1 ELSE 2+(i-1)%{k-1} END'
    return orig+rf"""ANALYZE t;
SELECT 1 / (((most_common_vals::text::int[])[1]=1)::int) AS verified FROM pg_stats WHERE tablename='t' AND attname='tenant_id' \gset
INSERT INTO t SELECT i,{first},rpad('{a:06d}',{w},'q'),repeat('x',980) FROM generate_series({a},{b-1}) i;
INSERT INTO t SELECT {b},{tenant},rpad(lpad(i::text,6,'0'),{w},'q'),repeat('x',980) FROM generate_series({b},{b+n-1}) i;
VACUUM t;
"""
def render(p):
    if p['group']!='shift':return pd.render(p)
    return shape_fixture(p),*pt.main(p,pt.keys(p),{})
def cases():
    for tag,x in t.cases('peek_pin',jobs,render):
        yield tag,x,*pt.summary(x)
def audit():
    xs=list(cases())
    for tag,x,refs,auto in xs:
        if x['params']['group']=='swap':continue
        print(tag,[(k,r['path'],r['b'],r['best'],r['plan_b'],[(w[7],w[1],w[2],w[4])for w in r['trace']])for k in 'XC'for r in [refs['peekfix','custom',k]]])
    for g in ('twins','new','swap','shift'):
        print(g)
        pt.totals([row for row in xs if row[1]['params']['group']==g],NAMES)
if __name__=='__main__':
    if '--guest' in sys.argv:pt.guest(jobs,render)
    else:audit()
