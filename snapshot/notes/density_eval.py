"""Verify the frozen root-only policies. New stage includes renumbered prefixes.
The diagnostic inventory is made in a separate connection only, outside the clock.
"""
import sys,random
from statistics import median
if __package__:from . import density_scan as d,density_twins as twin,density_fresh as df
else:import density_scan as d,density_twins as twin,density_fresh as df
v=d.v
t=d.t
p=v.p
NAMES=['base','btrootrun','btdensegate','btdenseprice']
AUX=d.AUX.replace("lab_leaves('t_by_id')::json","CASE WHEN lab_root_runs('t_by_id') <> '0 0' THEN lab_leaves('t_by_id')::json END")
NEW=[(8,18,184,37304),(8,86,96,53712),(32,13,256,30904),(32,73,112,62760)]
def holdout():
    for b,k,w,n in NEW:
        for layout in ['pile','fan','mixed','grow','spaced']:
            tag=f'native2-b{b}-k{k}-n{n}-{layout}'
            q=dict(tag=tag,k=k,initial=4*k,n=n,width=w,block=b,layout=layout,arms=p.ARM,
                   sizes=[18,42,99,194,336,589,1048,3066],hook=d.c.LIB,hook_build=d.c.BUILD)
            yield tag,v.params(q,'challenge')
def stream():
    yield from holdout()
    for tag,q in v.jobs():
        if q['stage']=='new':yield tag,q
    for tag,q in twin.jobs0():
        if q['layout']in ('early','late'):yield tag,q
    yield from df.jobs()
def jobs():
    for tag,q in stream():
        order=NAMES.copy();random.Random(tag+'order').shuffle(order)
        yield tag,dict(q,order=order,meter=d.PLUGIN[str(q['block'])],arms=p.ARM,reps=3)
def fixture(q):
    if q['stage']=='density':return df.fixture(q)
    if q['stage']=='twin':return twin.fixture(q)
    if q['layout']!='spaced':return v.fixture(q)
    k=q['k']
    sql=v.fixture(dict(q,layout='fan'))
    for target,rep in [(f'ELSE 1+(i-1)%{k}',f'ELSE 1+17*((i-1)%{k})'),(f'count(DISTINCT tenant_id)={k}',f'count(DISTINCT tenant_id)={2*k-1-(k-1)//17}')]:
        assert sql.count(target)==1
        sql=sql.replace(target,rep)
    return sql
def render(q):return d.fixture(q,fixture(q)),*p.batch(q)
def cases():
    for tag,x in t.cases('density_eval',jobs,render):
        assert x['aux_query']==AUX or (x['params']['n']==37304 and x['aux_query']==d.AUX)
        z=p.observe(x)
        if x['aux']['leaves'] is not None:n,g,count,holes,mass=d.shape(x)
        else:
            assert x['aux']['shape']=='0 0'
            n=g=holes=0
        for k in range(1,9):
            def cost(v):return z[v,k,'i'][0]['cost']
            threshold=n>=4 and 0<2*g<=n
            assert (cost('btrootrun')!=cost('base'))==threshold
            for vname in NAMES[-2:]:
                assert (cost(vname)!=cost('base'))==(threshold and not holes),(tag,n,g,holes,cost(vname),cost('base'))
            if threshold and not holes:
                assert cost('btrootrun')==cost('btdensegate')<=cost('btdenseprice')
        yield tag,x,z
def report(xs):
    for stage in ['challenge','new','density','twin']:
        for v in NAMES:
            rr=[(tag,k,z[v,k,'native'],z['base',k,'native'])for tag,x,z in xs if x['params']['stage']==stage for k in range(1,9)]
            if not rr:continue
            def price(u):return median(i['pe']for i in u)
            print(stage,v,len(rr),sum(u[0]['b']for _,_,u,_ in rr),sum(median(i['total_b']for i in u)for _,_,u,_ in rr),
                  sum(price(u)for _,_,u,_ in rr),sum(u[0]['path']!=b[0]['path']for _,_,u,b in rr),
                  max((round(price(u)/price(b),2),t,k)for t,k,u,b in rr))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,AUX)
    else:report(list(cases()))
