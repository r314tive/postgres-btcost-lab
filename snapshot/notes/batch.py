"""Compare two response curves for a censored physical point observation."""
import random,sys
from collections import defaultdict, Counter
from fractions import Fraction
if __package__:
    from . import bitmap_rare as old
else:
    import bitmap_rare as old
c,t,pt,e=old.c,old.t,old.e.pt,old.e
PRIMARY=['bmprove','bmfloor']
def jobs():
    for tag,q in old.jobs():
        vs=PRIMARY[:];random.Random(tag).shuffle(vs)
        yield tag,dict(q,order=vs)
def trace(sql,labels):
    statements=['SET client_min_messages=debug1;']
    n=0
    for line in sql.splitlines():
        if line.startswith('EXPLAIN ') and line.endswith(';'):
            statements.extend([r'\warn at '+str(n),line,r'\warn off'])
            n+=1
        else:statements.append(line)
    assert n==len(labels)
    return '\n'.join(statements)+'\n',labels
def render(q):
    setup,sql,labels=old.render(q)
    return setup,*trace(sql,labels)
def guest(j,r):pt.guest(j,r)
def summary(x):
    obs=c.summary(x)
    for part in x['parts']:
        v=part['v']
        for (m,arm,k,i,n),doc,log in zip(x['labels'],part['plans'],part['diag'],strict=True):
            point=obs[v,m,k,arm]
            data=[list(map(float,row))for row in log]
            for oid,size,runs,end,b,q,fee,col,scale,*extra in data:
                assert 0<=runs<=size and 0<=fee<=1 and q>=1 and col in (0,1)
                if extra:
                    levels,checks,gaps,mass,price=extra
                    assert 0<=mass<=1 and min(levels,checks,gaps,price)>=0
            assert not data or (arm!='generic' and v!='base')
            if i:
                assert data==point['trace'],(x['params']['tag'],v,m,k,arm,data,point)
            point.update(tag=x['params']['tag'],k=k,m=m,v=v,arm=arm,trace=data,suite=x['params']['suite'])
    return obs
def controls():
    return {tag:(x,z) for mod in (c,e.bl,old.s) for tag,x,z in mod.cases()if mod!=old.s or x['params']['suite'] in ('plus','swap')}
def annotate(obs,ref):
    for (v,m,k,a),r in obs.items():
        prices={j:ref['base',m,k,j]['b']for j in c.CTRL}
        assert r['b']==prices[r['path']],(v,m,k,a,r,prices)
        r.update(best=min(prices.values()),prices=prices)
def cases():
    control=controls()
    for tag,x in t.cases('bitmap_rare',old.jobs,old.render):
        if tag not in control:control[tag]=(x,c.summary(x))
    for tag,x in t.cases('batch',jobs,render):
        before,z=control[tag]
        if x['params']['suite'] in ('drift','layout'):e.checkpair(x,before)
        else:assert x['stats']==before['stats'] and x['setup']==before['setup']
        obs=summary(x)
        annotate(obs,z)
        yield tag,x,obs
def report(xs,arms=('native',)):
    groups=defaultdict(list)
    for tag,x,z in xs:
        for (v,m,k,a),r in z.items():
            if a in arms:groups[x['params']['suite'],m,a,v].append(r)
    for key,rs in sorted(groups.items()):
        print(*key,len(rs),*[sum(r[h]for r in rs)for h in ('b','plan_b','total_b','best')],
              max((Fraction(r['b'],r['best']),r['tag'],r['k'],r['path'])for r in rs),
              sum(r['b']==r['best']for r in rs))
if __name__=='__main__':
    if '--guest' in sys.argv:guest(jobs,render)
    else:report(list(cases()))
