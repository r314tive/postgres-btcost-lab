"""Condition probes on point estimates. Include new above-threshold duplicates."""
import sys
if __package__:
    from . import bitmap_stale as s
else:
    import bitmap_stale as s
t,c,e=s.t,s.c,s.e
def jobs():
    for tag,q in s.jobs():yield tag,dict(q,order=['bmrare'])
    for b,w,k in [(8,344,1),(32,806,1),(8,302,37),(32,712,83)]:
        tag=f'b{b}-w{w}-k{k}-repeat'
        yield tag,dict(c.params(dict(tag=tag,k=k,n=5250,width=w,block=b,suite='repeat',shape='uniform')),order=['base','bmrare','bmguard'])
def render(q):
    if q['suite']!='repeat':return s.render(q)
    sql=e.pt.fixture(q)
    needle="rpad(lpad(i::text,6,'0')"
    assert needle in sql.split('ANALYZE t;')[0]
    sql=sql.replace(needle,"rpad(lpad(((i+4)/5)::text,6,'0')",1)
    args={k:v for k,v in c.keys(q).items()if k in 'XYC'}
    return sql+c.load_hook(),*c.sql(q,args,mem=(16384,))
def audit():
    refs={tag:(x,z)for tag,x,z in s.cases()}
    rows=[]
    for tag,x in t.cases('bitmap_rare',jobs,render):
        suite=x['params']['suite']
        z=c.summary(x)
        if tag in refs:
            old,ref=refs[tag]
            assert x['setup']==old['setup'] and x['stats']==old['stats']
        else:ref=z
        for (v,m,k,arm),r in z.items():
            if suite in ('plus','swap','repeat'):
                assert r['b']==ref['base',m,k,r['path']]['b']
                best=min(ref['base',m,k,a]['b']for a in c.CTRL)
            else:
                best=ref['base',m,k,arm]['best']
            if arm=='native':
                rows.append(dict(r,tag=tag,k=k,m=m,v=v,arm=arm,best=best,suite=suite))
    for suite in ('drift','layout','plus','swap','repeat'):
        for m in c.MEM:
            sub=[r for r in rows if r['suite']==suite and r['m']==m]
            if sub:
                for v in sorted(set(r['v']for r in sub)):
                    rs=[r for r in sub if r['v']==v]
                    print(suite,m,v,len(rs),*[sum(r[h]for r in rs)for h in ('b','plan_b','total_b','best')],
                          max((e.Fraction(r['b'],r['best']),r['tag'],r['k'])for r in rs))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:audit()
