"""Fixed workload transfer for the separator-spacing prototype."""
import sys,random
if __package__:
    from . import edge_new as n,edge_truth as b
else:
    import edge_new as n,edge_truth as b
e=n.e
p,c,t=e.p,e.c,e.t
NAMES=['bmturn','bmspan','bmsteps']
SUBSET=['n100224-R-suffix','b8-w320-k4-n4500-fresh','b8-w396-k127-m17-n6101-head-stale','b8-w320-k45-n3600-packed']
def jobs():
    for source,mod in [('packed',b),('novel',n),('prior',p),('reversal',e.e.r)]:
        for tag,q in mod.jobs():
            if source=='prior'and tag not in SUBSET:continue
            vs=NAMES[:]if source in ('prior','reversal')else ['bmsteps']
            random.Random(tag+'span').shuffle(vs)
            yield tag,dict(q,source=source,order=vs)
def render(q):
    if q['source']in ('prior','reversal'):return e.render(q)
    if q['source']=='packed':
        load=b.setup(q);args=b.args(q);mem=(16384,)
    else:
        load=n.d.fixture(q);args=n.d.keys(q);mem=c.MEM
    return load,*e.h.h.trace(*c.sql(q,args,actions=('native','generic'),mem=mem,hook=False))
def cases():
    refs={tag:(x,z)for mod in (b,n,e.e.r,p) for tag,x,z in mod.cases()if mod!=p or tag in SUBSET}
    for tag,x in t.cases('edge_transfer',jobs,render):
        old,ref=refs[tag]
        z=e.e.merge(tag,x,e.summary(x),refs[tag],False)
        z.update({key:v for key,v in ref.items()if key[0]in ('bmturn','bmspan') and key[3]in ('native','generic')})
        yield tag,x,z
def report(xs):
    names=['bmshrink',*NAMES]
    p.table(xs,names=names)
    for group in ('reversal','packed','novel','prior'):
        p.table([s for s in xs if s[1]['params']['source']==group],group,names=names)
    p.changes(xs,'bmsteps','bmspan')
    for tag,x,z in xs:
        if tag in SUBSET:
            for m,k in ((16384,'Q'),(64,'C'),(16384,'a_hot'),(16384,'full')):
                if ('bmsteps',m,k,'native')not in z:continue
                q=z['bmsteps',m,k,'native']
                print(tag,k,[(v,z[v,m,k,'native']['b'])for v in names],q['best'],q['fences'][:1],q['spans'][:1])
if __name__=='__main__':
    if '--guest'in sys.argv:e.guest(jobs,render)
    else:report(list(cases()))
