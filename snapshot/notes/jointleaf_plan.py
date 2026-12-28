"""Factorial planner/AM experiment on 16 fresh tables, with different id ranks.
Every build has independent forced EXPLAINs and a native unconstrained optimizer.
"""
import sys,random
from statistics import median
if __package__:from . import density_eval as e
else:import density_eval as e
p=e.p
v=e.v
d=e.d
t=e.t
NAMES=['base','btleafline','btdensegate','btjointgate','btdenseprice','btjointprice']
GROUPS=list(zip(NAMES[::2],NAMES[1::2]))
DESIGN=[(8,24,128,39760),(8,62,264,49120),(32,15,168,36100),(32,97,128,56280)]
SIZES=[9,44,93,177,351,706,1286,2872]
ID=3100000019
def stream():
    for idx,(b,k,w,n) in enumerate(DESIGN):
        for layout in ['pile','fan','mixed','grow']:
            tag=f'cross-b{b}-k{k}-n{n}-{layout}'
            ranks=[0,1,2,3]
            offsets=[[0,90000+8*n,90000+16*n,90000+32*n][ranks[(j+idx)%4]]for j in range(8)]
            q=dict(tag=tag,k=k,initial=4*k,n=n,width=w,block=b,layout=layout,arms=p.ARM,
                   sizes=SIZES,hook=d.c.LIB,hook_build=d.c.BUILD,offsets=offsets)
            yield tag,v.params(q,'cross')
def fixture(q):
    sql=v.fixture(q)
    old='CASE WHEN rn=1 THEN akey ELSE 100000+i END'
    assert sql.count(old)==1
    lookup=' '.join(f'WHEN {j} THEN {off+j}'for j,off in enumerate(q['offsets'],1))
    new=f'CASE WHEN rn=1 THEN CASE akey {lookup} ELSE 900 END ELSE 90000+32*i END'
    return sql.replace(old,new)
def keys(q,probe):
    for j,off in enumerate(q['offsets'],1):
        orig=str(ID+43*j)
        assert orig in probe
        probe=probe.replace(orig,str(ID+43*(off+j)))
    return probe
def jobs():
    for tag,q in stream():
        order=NAMES.copy();random.Random(tag+'order').shuffle(order)
        yield tag,dict(q,order=order,meter=d.PLUGIN[str(q['block'])],arms=p.ARM,reps=3)
def render(q):
    probe,labels=p.batch(q)
    return d.fixture(q,fixture(q)),keys(q,probe),labels
def verify(x):
    assert x['aux_query']==e.AUX
    z=p.observe(x)
    for plain,fast in GROUPS:
        for j in range(1,9):
            for a in p.ARM:
                b=z[plain,j,a][0];u=z[fast,j,a][0]
                assert (u['path'],u['search'],u['cost'],u['b'])==(b['path'],b['search'],b['cost'],b['b'])
    return z
def cases():
    for tag,x in t.cases('jointleaf_plan',jobs,render):
        z=verify(x)
        n,g,_,holes,_=d.shape(x) if x['aux']['leaves']is not None else (0,0,0,0,0)
        changed=z['base',1,'i'][0]['cost']!=z['btdensegate',1,'i'][0]['cost']
        assert changed==(n>=4 and 0<2*g<=n and holes==0)
        yield tag,x,z
def report(xs,names=NAMES):
    for v in names:
        rr=[(tag,j,z[v,j,'native'],z['base',j,'native'])for tag,x,z in xs for j in range(1,9)]
        def val(u,k):return median(r[k]for r in u)
        print(v,len(rr),[sum(val(u,k)for _,_,u,_ in rr)for k in ('b','total_b','us','prep','pe')],
              sum(u[0]['path']!=b[0]['path']for _,_,u,b in rr),max((round(val(u,'pe')/val(b,'pe'),2),tag,j)for tag,j,u,b in rr))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,e.AUX)
    else:report(list(cases()))
