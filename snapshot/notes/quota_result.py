"""No selector extension in the native arm. Primary metric B for warm executions.
The second metric charges the measured planning work too. Compare on fresh cases separately."""
from statistics import median
import random,sys
if __package__:from . import quota_plain as p
else:import quota_plain as p
s=p.s
t=p.t
c=p.c
NAMES=['base','btrootrun']
PLUGIN={'source':'67f3e088c89132e572ca849da922dce02cae2680f3ec5abd9b623165c5b67db3',
        '8':'d9155a6257c0732f915c73681767177efd94aef1a828e62cb6723fdbbe171444',
        '32':'af7b62df963abafc8a4c18ee7e40fe73e12d9f7ea2230a874d8c2041de66686a'}
AUX="""SELECT lab_root_runs('t_by_id') AS shape,count(DISTINCT tenant_id) AS actual FROM t"""
FRESH=[(8,12,248,28316),(8,52,84,47012),(32,31,308,39744),(32,163,120,51400)]
def params(q,stage):
    order=NAMES.copy();random.Random(q['tag']+'root').shuffle(order)
    return dict(q,order=order,stage=stage,shape=PLUGIN[str(q['block'])],reps=3)
def jobs():
    for tag,q in p.jobs():
        yield tag,params(q,'old')
    for b,k,w,n in FRESH:
        for layout in ('pile','fan','grow','mixed'):
            tag=f'fresh-b{b}-k{k}-w{w}-{layout}'
            q=dict(tag=tag,k=k,initial=4*k,n=n,width=w,block=b,layout=layout,arms=p.ARM,
                   sizes=[12,35,83,147,293,648,1751,3677],hook=c.LIB,hook_build=c.BUILD)
            yield tag,params(q,'new')
def fixture(q):
    if q['layout']!='mixed':load=p.fixture(q)
    else:
        n=q['n']
        src=f'1+(i-1)%{n//4}'
        load=p.fixture(dict(q,layout='grow'))
        assert load.count(src)==1
        # The first 40% of the inserted keys cover all tenants. The other
        # 60% concentrate on one tenant. rn=1 stays on tenant 1.
        # Skip the fixed rn=1 rows in the assignment counter, or a few
        # tenants vanish when there is less than a second complete cycle.
        assign=f'1+((row_number() OVER (PARTITION BY (rn=1) ORDER BY i)-1)%{n//4})::int'
        load=load.replace(src,f'(CASE WHEN i<={2*n//5} THEN {assign} ELSE 1 END)')
    return load+c.load_hook().replace('bt_bitmap','bt_tail_qshape').replace(c.LIB,q['shape'])+"""
CREATE FUNCTION lab_root_runs(regclass) RETURNS text AS '$libdir/bt_tail_qshape','lab_root_runs'
LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
REVOKE ALL ON FUNCTION lab_root_runs(regclass) FROM PUBLIC;
"""
def render(q):return fixture(q),*p.batch(q)
def cases():
    for tag,x in t.cases('quota_result',jobs,render):
        assert x['aux_query']==AUX
        z=p.observe(x)
        n,runs=map(int,x['aux']['shape'].split())
        changed=z['base',1,'i'][0]['cost']!=z['btrootrun',1,'i'][0]['cost']
        assert changed==(runs>0 and n>=4 and 2*runs<=n),(tag,runs,n,changed)
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        print(tag,x['aux']['actual'],x['aux']['shape'],z['base',1,'i'][0]['b'],
              [(v,z[v,1,'i'][0]['cost'],','.join(z[v,k,'native'][0]['path']for k in range(1,9)))for v in NAMES])
    for stage in ['old','new']:
        for v in NAMES:
            rr=[(tag,k,z[v,k,'native'],z['base',k,'native'])for tag,x,z in xs if x['params']['stage']==stage for k in range(1,9)]
            if not rr:continue
            print(stage,v,len(rr),sum(u[0]['b']for _,_,u,_ in rr),sum(median(r['pe']for r in u)for _,_,u,_ in rr),
                  sum(u[0]['b']<b[0]['b']for _,_,u,b in rr),sum(u[0]['b']>b[0]['b']for _,_,u,b in rr),
                  max((u[0]['b']/b[0]['b'],t,k)for t,k,u,b in rr))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,AUX)
    else:report(list(cases()))
