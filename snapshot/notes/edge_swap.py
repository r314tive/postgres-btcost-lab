"""Ablate the choice of denominator, with no change to the heap cost."""
import sys,random
if __package__:
    from . import run_new as r,run_limits as lim
else:
    import run_new as r,run_limits as lim
h=r.rh
p,c,t=h.p,h.c,h.t
NAMES=['bmflip','bmshared','bmside']
def design():
    for source,mod in [('reversal',r),('indep',lim),('prior',p)]:
        for tag,q in mod.jobs():
            yield tag,dict(q,source=source)
def jobs():
    for tag,q in design():
        vs=NAMES[:2] if q['source']=='prior' else NAMES[:]
        random.Random('edge'+tag).shuffle(vs)
        yield tag,dict(q,order=vs)
def render(q):
    if q['source']=='prior':return p.render(q)
    if q['source']=='indep':
        load=lim.setup(q);args={'both':("'x',42",60000),'rare':("'y',43",5000)}
        mem=(16384,)
    else:
        load=r.d.fixture(q);args=r.d.keys(q);mem=c.MEM
    return load,*h.h.trace(*c.sql(q,args,actions=('native','generic'),mem=mem,hook=False))
def controls():
    return {tag:(x,z)for mod in (r,lim,p) for tag,x,z in mod.cases()}
def merge(tag,x,z,old,compare):
    y,ref=old
    assert y['setup'] in (x['setup'],x['setup']+c.load_hook())
    assert x['stats']==y['stats'],tag
    assert [r['bytes']for r in x['physical']]==[r['bytes']for r in y['physical']]
    for (v,m,k,a),q in z.items():
        b=ref['bmshrink',m,k,a]
        assert q['b']==b['prices'][q['path']],(tag,v,m,k,a,q,b)
        if compare:assert [l[1:]for l in q['trace']]==[l[1:]for l in b['trace']],(tag,v,m,k,a)
        q.update(best=b['best'],prices=b['prices'])
    z.update({key:v for key,v in ref.items()if key[0] in ('bmshrink','bmside') and key[3]in ('native','generic')})
    return z
def cases():
    before=controls()
    for tag,x in t.cases('edge_swap',jobs,render):
        z=h.summary(x)
        for (v,m,k,a),q in z.items():
            for i,j,*_ in q['joint']:
                if v=='bmshared':assert min(i,j)>0
                if v=='bmside':assert j>0
        yield tag,x,merge(tag,x,z,before[tag],True)
def report(xs,names=NAMES):
    ns=['bmshrink',*names]
    p.table(xs,names=ns)
    for group in ('reversal','indep','prior'):
        p.table([s for s in xs if s[1]['params']['source']==group],group,names=ns)
    for tag,x,z in xs:
        if 'w444' in tag and 'fresh'in tag:
            print(tag,[(v,z[v,64,'zero','native']['b'])for v in ns])
    p.changes(xs,names[0])
if __name__=='__main__':
    if '--guest'in sys.argv:h.guest(jobs,render)
    else:report(list(cases()))
