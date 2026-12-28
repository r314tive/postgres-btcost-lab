"""No hook to force paths. Replay the 58 fixtures with three planner variants."""
import random,sys
if __package__:
    from . import batch_test as b
else:
    import batch_test as b
h,c,t=b.h,b.c,b.t
NAMES=['bmpivot','bmcharge','bmweight']
def jobs():
    for mod in (h,b):
        for tag,q in mod.jobs():
            vs=NAMES[:]; random.Random('pivot'+tag).shuffle(vs)
            yield tag,dict(q,order=vs)
def setup(q):
    suite=q['suite']
    if suite in ('fresh','stale'):return b.d.fixture(q),b.d.keys(q)
    if suite in ('drift','layout'):return h.e.unwrap(q)
    sql=h.old.render(q)[0]
    assert sql.endswith(c.load_hook())
    return sql[:-len(c.load_hook())],{k:v for k,v in c.keys(q).items()if suite!='repeat' or k in 'XYC'}
def render(q):
    load,args=setup(q)
    mem=(16384,)if q['suite'] in ('swap','plus','repeat')else c.MEM
    return load,*h.trace(*c.sql(q,args,actions=('native','generic'),mem=mem,hook=False))
def cases():
    refs={tag:(x,z)for mod in (h,b)for tag,x,z in mod.cases()}
    for tag,x in t.cases('pivot_sweep',jobs,render):
        old,z=refs[tag]
        def norm(y):
            return [{k:v for k,v in row.items()if k not in ('relfilenode','relallvisible')}for row in y['physical']]
        assert norm(old)==norm(x) and old['stats']==x['stats'],tag
        assert old['setup'] in (x['setup'],x['setup']+c.load_hook())
        obs=h.summary(x)
        for (v,m,k,arm),r in obs.items():
            ref=z['bmfloor',m,k,arm]
            assert r['b']==ref['prices'][r['path']],(tag,v,m,k,arm,r)
            for new,prev in zip(r['trace'],ref['trace'],strict=True):
                assert new[1:3]+new[4:6]==prev[1:3]+prev[4:6],(tag,v,m,k,arm,new,prev)
                # The pivot versions also check the physical rightmost page.
                assert prev[3]<=new[3]
            r.update(best=ref['best'],prices=ref['prices'])
        yield tag,x,obs
if __name__=='__main__':
    if '--guest'in sys.argv:h.guest(jobs,render)
    else:h.report(list(cases()))
