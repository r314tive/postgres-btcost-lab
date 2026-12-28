"""Factorial replay of heap locality and directional overlap on fixed SQL."""
import inspect,sys,random
from collections import Counter,defaultdict
from math import isclose,ceil
from fractions import Fraction
if __package__:
    from . import joint_cap as cap
else:
    import joint_cap as cap
s=cap.s
t,c,h=s.t,s.c,s.h
NAMES=['bmshrink','bmrun','bmside','bmdual']
def jobs():
    tab=dict(s.jobs())
    prev=dict(cap.jobs())
    def ordering(tag):
        n=tab[tag]['suite']
        return (('suffix','pair','layout','even','hide','skew','fresh','stale','drift','swap','repeat','plus').index(n),tag)
    for tag in sorted(tab,key=ordering):
        vs=NAMES[1:]if tag in prev else NAMES[:]
        random.Random('runs'+tag).shuffle(vs)
        yield tag,dict(tab[tag],order=vs)
def render(q):return s.render(q)
def guest(j,r):
    src=inspect.getsource(h.pt.guest)
    target="            elif cur is not None and 'labpeek ' in line:"
    assert src.count(target)==1
    src=src.replace(target,"""            elif cur is not None and 'labruns ' in line:
                diag[cur].append(line.split('labruns ',1)[1].split())
            elif cur is not None and 'labjoint ' in line:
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
            assert all(len(l)in (6,9,14) for l in data)
            traces=[l for l in data if len(l)==14]
            joint=[l for l in data if len(l)==6]
            runs=[l for l in data if len(l)==9]
            assert not data or arm!='generic'
            for u,w,both,shorter,prior,post in joint:
                assert 0<=both<=min(u,w) and 0<=post<=prior<=shorter<=1
                den=(w,) if v in ('bmside','bmdual')else (u,w)
                assert any(isclose(post,min(prior,(both*shorter+prior)/(r+1)),rel_tol=1e-12)for r in den if r>0)
            for slot,bitmap,size,R,A,Q,T,H,J in runs:
                assert 0<=A<R<=size<=Q and size>=2 and 0<=J<=H
                if v in ('bmrun','bmdual'):
                    count=R*Q/size
                    if bitmap or not slot:count=min(count,T)
                    assert isclose(count,H) and isclose(J,(count-1)*A/max(1,R-1))
            if i:assert data==point['data'],(x['params']['tag'],m,k,arm,v)
            point.update(tag=x['params']['tag'],k=k,m=m,v=v,arm=arm,data=data,trace=traces,joint=joint,runs=runs,suite=x['params']['suite'])
    return obs
def merge(x,obs,before):
    old,z=before
    assert old['setup']==x['setup'] and old['probe']==x['probe'] and old['stats']==x['stats']
    prev=next(iter(z))[0]
    for (v,m,k,arm),r in obs.items():
        ref=z[prev,m,k,arm]
        assert r['b']==ref['prices'][r['path']],(v,m,k,arm,r)
        assert [l[1:]for l in r['trace']]==[l[1:]for l in ref['trace']],(v,m,k,arm,r['trace'],ref['trace'])
        r.update(best=ref['best'],prices=ref['prices'])
    if prev=='bmshrink':obs.update(z)
    return obs
def cases():
    before={tag:(x,z)for tag,x,z in cap.cases()}
    for tag,x,z in s.cases():
        if tag not in before:before[tag]=(x,z)
    for tag,x in t.cases('run_probe',jobs,render):
        yield tag,x,merge(x,summary(x),before[tag])
def table(xs,name='all',group=lambda q:True,names=NAMES):
    groups=defaultdict(list)
    for tag,x,z in xs:
        for (v,m,k,a),r in z.items():
            if a=='native' and group(r):
                groups[v].append((r,z[names[0],m,k,a]))
    for v in names:
        rows=groups[v]
        print(name,v,len(rows),*[sum(r[key]for r,b in rows)for key in ('b','plan_b','total_b','best')],
              sum(r['b']<b['b']for r,b in rows),sum(r['b']>b['b']for r,b in rows),
              max((Fraction(r['b'],r['best']),r['tag'],r['k'],r['m'])for r,b in rows))
def changes(xs,v='bmdual',base='bmshrink'):
    rows=[]
    for tag,x,z in xs:
        for (name,m,k,a),r in z.items():
            if name==v and a=='native':
                ref=z[base,m,k,a]
                if r['b']!=ref['b']:rows.append((tag,m,k,ref['path'],ref['b'],r['path'],r['b'],r['best']))
    rows.sort(key=lambda t:t[6]-t[4])
    print('changes',v)
    for row in rows[:6]+rows[-6:]:print(*row)
if __name__=='__main__':
    if '--guest'in sys.argv:guest(jobs,render)
    else:
        xs=list(cases())
        table(xs)
        for group in (('pair','suffix'),('layout',),('even','skew','hide'),('drift','swap','repeat','plus'),('fresh','stale')):
            table(xs,group[0],lambda r:r['suite']in group)
        changes(xs)
