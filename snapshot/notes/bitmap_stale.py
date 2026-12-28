"""Pure growth gate at the optimizer. Test cancellation on equal-size replacement."""
import random,sys
if __package__:
    from . import bitmap_eval as e
else:
    import bitmap_eval as e
t,c=e.t,e.c
NAMES=['base','bmguard','bmstale']
def jobs():
    for tag,q in e.jobs():
        vs=NAMES[:];random.Random(tag).shuffle(vs)
        yield tag,dict(q,order=vs)
    for b,w,k in [(8,344,1),(32,806,1),(8,302,37),(32,712,83)]:
        for replace in (False,True):
            tag=f'b{b}-w{w}-k{k}-'+('swap' if replace else 'plus')
            vs=NAMES[:];random.Random(tag).shuffle(vs)
            yield tag,dict(c.params(dict(tag=tag,k=k,n=5250,width=w,block=b,suite='swap' if replace else 'plus',shape='uniform')),order=vs)
def render(q):
    if q['suite'] in ('layout','drift'):return e.render(q)
    sql=e.pt.fixture(q)
    if q['suite']=='swap':
        sql=sql.replace('ANALYZE t;','ANALYZE t;\nDELETE FROM t WHERE id<=10500;')
    return sql+c.load_hook(),*c.sql(q,c.keys(q),mem=(16384,))
def cases():
    control={tag:(x,z)for mod in (c,e.bl)for tag,x,z in mod.cases()}
    it=t.cases('bitmap_stale',jobs,render)
    for tag,x in it:
        if tag in control:
            yield from e.joined([(tag,x)],control)
            continue
        z=c.summary(x)
        n=15000 if x['params']['suite']=='swap' else 25500
        assert [j['reltuples']for j in x['physical']]==[n,15000,15000]
        for (v,m,k,arm),r in z.items():
            ctr={a:z['base',m,k,a]for a in c.CTRL}
            assert r['b']==ctr[r['path']]['b'],(tag,m,v,k,r)
            r.update(tag=tag,k=k,m=m,v=v,arm=arm,best=min(q['b']for q in ctr.values()),suite=x['params']['suite'])
        yield tag,x,z
def audit():
    xs=list(cases())
    for suite in ('drift','layout','plus','swap'):
        for m in c.MEM:
            rows=[r for tag,x,z in xs for r in z.values()if r['suite']==suite and r['m']==m]
            if not rows:continue
            print(suite,m)
            e.report(rows,NAMES)
            for tag,x,z in xs:
                if x['params']['suite']==suite and m==16384 and (suite in ('swap','plus') or 'fresh'in tag):
                    print(tag,[[z[v,m,k,'native'][j]for k in 'XC'for j in ('path','b','plan_b','best')]for v in NAMES])
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
