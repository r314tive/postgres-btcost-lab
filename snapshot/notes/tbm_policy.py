"""Test pressure relief at different bitmap occupancies, preserving the planner."""
import sys,random
from collections import Counter,defaultdict
from fractions import Fraction
if __package__:
    from . import bitmap_loss as loss
else:
    import bitmap_loss as loss
t,c,d=loss.t,loss.c,loss.d
NAMES=['base','tbunit','tbgeom']
def jobs():
    for tag,p in d.jobs():
        vs=NAMES[:];random.Random(tag).shuffle(vs)
        yield tag,dict(c.params(p),order=vs)
def limits(p):
    # Include the exactness boundary for a striped table in this block size.
    return (64,128,224,225,16384) if p['block']==8 else (64,128,309,310,16384)
def render(p):
    args={k:v for k,v in d.keys(p).items()if k in ('full','partial','one','zero')}
    return d.fixture(p)+c.load_hook(),*c.sql(p,args,actions=('native','ai','ia'),mem=limits(p))
def compare(x):
    obs=c.summary(x)
    for (v,m,k,a),r in obs.items():
        ref=obs['base',m,k,a]
        assert all(r[j]==ref[j]for j in ('path','n','cost','ix')),(x['params']['tag'],v,m,k,a,r,ref)
        if 'heap' in r:assert r['heap']==r['exact']+r['lossy']
        if not ref['lossy'] and m==16384:assert (r['b'],r['recheck'])==(ref['b'],ref['recheck'])
    return obs
def cases():
    before={tag:(x,z)for tag,x,z in loss.bl.cases()}
    for tag,x in t.cases('tbm_policy',jobs,render):
        old,ref=before[tag];assert old['setup']==x['setup']
        obs=compare(x)
        for (v,m,k,a),r in obs.items():
            if v=='base' and m in c.MEM:
                assert all(r[j]==ref[v,m,k,a][j] for j in ('b','path','ix','lossy','recheck')),(tag,m,k,a)
        yield tag,x,obs
def audit(xs):
    groups=defaultdict(list)
    for tag,x,z in xs:
        for (v,m,k,a),r in z.items():
            base=z['base',m,k,a]
            groups[v,a].append((Fraction(r['b'],base['b']),tag,m,k,r,base))
    for (v,a),rs in sorted(groups.items()):
        print(v,a,len(rs),*[sum(y[4][f] for y in rs)for f in ('b','lossy','recheck')],Counter((y[0]>1)-(y[0]<1)for y in rs),
              max((y[0],y[1],y[2],y[3])for y in rs),min((y[0],y[1],y[2],y[3])for y in rs))
    for tag,x,z in xs:
        if 'k1-n3600-striped' not in tag:continue
        for m in limits(x['params']):
            print(tag,m,[(v,r['path'],r['b'],r['lossy'],r['recheck'])for v in NAMES for r in [z[v,m,'zero','native']]])
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit(list(cases()))
