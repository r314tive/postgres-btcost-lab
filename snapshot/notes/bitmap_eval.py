"""Natural plans with physical selectivity signals. No force hook loaded."""
import sys,random
from collections import Counter
from fractions import Fraction
if __package__:
    from . import bitmap_layout as bl
else:
    import bitmap_layout as bl
c,t,pt=bl.c,bl.t,bl.c.pt
NAMES=['base','peekgate','bmpeek','bmguard']
def jobs():
    for suite,mod in [('drift',c),('layout',bl)]:
        for tag,p in mod.jobs():
            vs=NAMES[:];random.Random(tag).shuffle(vs)
            yield tag,dict({k:v for k,v in p.items()if k not in ('hook','hook_build')},suite=suite,order=vs)
def unwrap(p):
    if p['suite']=='drift':return c.g.render(p)[0],c.keys(p)
    return bl.data.fixture(p),bl.data.keys(p)
def compare(p,load,args):
    sql,labels=c.sql(p,args,actions=('native','generic'),hook=False)
    return load,sql,labels
def render(p):return compare(p,*unwrap(p))
def checkpair(x,original):
    def stats(r):return [z for z in r['stats'] if z['attname']!='pad']
    def phys(r):return [{k:v for k,v in z.items()if k not in ('relfilenode','relallvisible')}for z in r['physical']]
    assert x['setup']+c.load_hook()==original['setup']
    assert phys(x)==phys(original) and stats(x)==stats(original)
def joined(xs,control):
    for tag,x in xs:
        old,ref=control[tag]
        checkpair(x,old)
        obs=c.summary(x)
        for (v,m,k,arm),r in obs.items():
            ctr={a:ref['base',m,k,a]for a in c.CTRL}
            assert r['b']==ctr[r['path']]['b'],(tag,m,v,k,r,ctr[r['path']])
            if v=='base':
                before=ref['base',m,k,arm]
                assert (r['path'],r['cost'])==(before['path'],before['cost']),(tag,v,m,k,r,before)
            r.update(tag=tag,k=k,m=m,v=v,arm=arm,best=min(q['b']for q in ctr.values()),suite=x['params']['suite'])
        yield tag,x,obs
def cases():
    control={tag:(x,z)for mod in (c,bl)for tag,x,z in mod.cases()}
    yield from joined(t.cases('bitmap_eval',jobs,render),control)
def report(rows,names=NAMES):
    for v in names:
        for arm in ('native','generic'):
            z=[r for r in rows if r['v']==v and r['arm']==arm]
            print(v,arm,len(z),*[sum(r[key]for r in z)for key in ('b','plan_b','total_b','best')],
                  Counter(r['path']for r in z),max((Fraction(r['b'],r['best']),r['tag'],r['k'])for r in z))
def audit():
    xs=list(cases())
    for suite in ('drift','layout'):
        for m in c.MEM:
            print(suite,m)
            report([r for tag,x,z in xs for r in z.values()if r['suite']==suite and r['m']==m])
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
