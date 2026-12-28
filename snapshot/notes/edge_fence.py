"""Observe separator TIDs and then keep every observed separator fixed."""
import sys,random
from fractions import Fraction as F
if __package__:
    from . import edge_pair as p
else:
    import edge_pair as p
e,c,t=p.e,p.c,p.t
NAMES=['base','bmturn','bmspan','bmsteps']
HIDDEN="""p=14 AND s=1 OR p=220 AND s>=81 OR p=221 AND s>=28
        OR (p BETWEEN 480 AND 1526 AND ((p-480)%261=0 AND s=157 OR (p-480)%261 IN (1,2) AND s>=28))
        OR p=1583 AND s>=101"""
def jobs():
    for k in ('U','S','D','L','R','Z','T','F'):
        tag='b8-'+k
        vs=NAMES[:];random.Random(k+'fence').shuffle(vs)
        yield tag,dict(c.params(dict(tag=tag,block=8,suite='fence',world=k)),order=vs)
def render(q):
    if q['world']!='U':return p.render(q)
    sql,probe,labels=p.render(dict(q,world='S'))
    s=p.RULES['S'][0]
    assert sql.count(s)==1
    return sql.replace(s,HIDDEN),probe,labels
def cases():
    refs={k:(x,z,a,i)for k,x,z,a,i in p.cases()}
    for tag,x in t.cases('edge_fence',jobs,render):
        assert x['aux_query']==p.AUX
        z=e.summary(x)
        e.h.h.annotate(z,z)
        rows=x['aux']['tids']
        a=[(b,o)for b,o,f,g in rows if f]
        i=[(b,o)for b,o,f,g in rows if g]
        assert len(a)==2198 and len(i)==44588
        q=x['params']['world']
        both=set(a)&set(i)
        if q in 'DSU':assert both=={(34,1)}
        ref,pr,ra,ri=refs['S' if q=='U' else q]
        assert i==ri and x['stats']==ref['stats']
        if q!='U':
            assert a==ra and x['setup']==ref['setup']
            assert z['base',16384,'Q','native']['prices']==pr['base',16384,'Q','native']['prices']
        else:
            assert a[:314]==ra[:314]and a[-314:]==ra[-314:]and a[260::261]==ra[260::261]
        d={arm:z['base',16384,'Q',arm] for arm in c.CTRL}
        assert d['ba']['ix'][0][0]==11 and d['bi']['ix'][0][0]==177
        assert d['a']['b']==11+len({b for b,o in a})
        assert d['ai']['b']==188+len({b for b,o in both})
        yield q,x,z,a,i
def report(xs):
    for k,x,z,a,i in xs:
        r=z['bmsteps',16384,'Q','native']
        print(k,r['prices'],r['fences'][:1],[(int(l[5]),int(l[6]))for l in r['fences']])
        print([(v,z[v,16384,'Q','native']['path'],z[v,16384,'Q','native']['b'],z[v,16384,'Q','native']['plan_b'])for v in NAMES])
    obs={k:z['bmsteps',16384,'Q','native']for k,x,z,a,i in xs}
    for l,r in ('US','DS','LR'):
        a,b=obs[l],obs[r]
        targets={arm:(F(a['prices'][arm],a['best']),F(b['prices'][arm],b['best']))for arm in c.CTRL}
        w,y=targets['ai'][0],targets['a'][1]
        prob=(w-1)/(w+y-2)
        print(l,r,min(max(pair)for pair in targets.values()),prob,prob+(1-prob)*w)
if __name__=='__main__':
    if '--guest'in sys.argv:e.guest(jobs,render,p.AUX)
    else:report(list(cases()))
