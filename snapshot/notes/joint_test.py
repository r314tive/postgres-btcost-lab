"""Observe both prefixes and the empirical overlap on their shared TID horizon."""
import sys,inspect
from math import isclose
if __package__:
    from . import pivot_sweep as sw,pivot_transfer as tr,pivot_pair as pp
else:
    import pivot_sweep as sw,pivot_transfer as tr,pivot_pair as pp
h,t,c=sw.h,sw.t,sw.c
NAMES=['bmjoint']
def jobs():
    for mod in (sw,tr,pp):
        for tag,q in reversed(list(mod.jobs())):
            yield tag,dict(q,order=NAMES)
def render(q):
    if q['suite'] in ('even','hide','skew'):
        setup=tr.fixture(q)
        w=q['width']
        args={'Q':(f"lpad('1',{w},'0'),1",q['j']),'rare':(f"lpad('1001',{w},'0'),1001",1)}
    elif q['suite'] in ('pair','suffix'):
        setup=pp.render(q)[0][:-len(c.load_hook())]
        args={'Q':("'00000001',1",0)}
    else:return sw.render(q)
    return setup,*h.trace(*c.sql(q,args,actions=('native','generic'),mem=(16384,),hook=False))
def guest(j,r):
    src=inspect.getsource(h.pt.guest)
    target="            elif cur is not None and 'labpeek ' in line:"
    assert src.count(target)==1
    src=src.replace(target,"""            elif cur is not None and 'labjoint ' in line:
                diag[cur].append(line.split('labjoint ',1)[1].split())
"""+target)
    env=dict(vars(h.pt));exec(src,env)
    env['guest'](j,r)
def summary(x):
    obs=c.summary(x)
    for part in x['parts']:
        v=part['v']
        for (m,arm,k,i,n),doc,log in zip(x['labels'],part['plans'],part['diag'],strict=True):
            point=obs[v,m,k,arm]
            data=[list(map(float,row))for row in log]
            assert all(len(l)in (6,14) for l in data)
            traces=[l for l in data if len(l)==14]
            joint=[l for l in data if len(l)==6]
            assert not data or arm!='generic'
            for u,w,both,shorter,prior,post in joint:
                assert 0<=both<=min(u,w) and 0<=post<=shorter<=1
                ceiling=prior if v=='bmshrink' else shorter
                assert any(isclose(post,min(ceiling,(both*shorter+prior)/(r+1)),rel_tol=1e-12)for r in (u,w)if r>0)
            if i:assert data==point['data']
            point.update(tag=x['params']['tag'],k=k,m=m,v=v,arm=arm,data=data,trace=traces,joint=joint,suite=x['params']['suite'])
    return obs
def refs():
    for tag,x,z in sw.cases():yield tag,x,z,'bmweight'
    for tag,x,z in tr.cases():yield tag,x,z,'bmweight'
    for tag,x in t.cases('pivot_pair',pp.jobs,pp.render):
        meta,z=pp.p.view(x)
        yield tag,x,{(v,16384,'Q',a):r for (v,a),r in z.items()},'bmcharge'
def cases():
    before={tag:(x,z,v)for tag,x,z,v in refs()}
    for tag,x in t.cases('joint_test',jobs,render):
        old,z,refv=before[tag]
        assert old['setup'] in (x['setup'],x['setup']+c.load_hook())
        assert old['stats']==x['stats']
        obs=summary(x)
        for (v,m,k,arm),r in obs.items():
            ref=z[refv,m,k,arm]
            assert r['b']==ref['prices'][r['path']],(tag,v,m,k,arm,r)
            assert [l[1:]for l in r['trace']]==[l[1:]for l in ref['trace']],(tag,m,k,arm,r['trace'],ref['trace'])
            r.update(best=ref['best'],prices=ref['prices'],before=ref)
        yield tag,x,obs
def report(xs):
    h.report(xs)
    rows=[r for tag,x,z in xs for r in z.values()if r['arm']=='native']
    cnt=h.Counter((r['b']>r['before']['b'])-(r['b']<r['before']['b'])for r in rows)
    print('native',len(rows),'with joint',sum(bool(r['joint'])for r in rows),cnt)
    for r in sorted(rows,key=lambda y:abs(y['b']-y['before']['b']),reverse=True)[:12]:
        print(r['tag'],r['m'],r['k'],r['before']['path'],r['before']['b'],r['path'],r['b'],r['best'],r['joint'][:1])
if __name__=='__main__':
    if '--guest'in sys.argv:guest(jobs,render)
    else:report(list(cases()))
