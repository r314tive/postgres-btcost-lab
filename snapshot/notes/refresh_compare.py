"""Prospective paired ANALYZE control, supplementary and not part of the frozen holdout."""
from pathlib import Path
import json,sys,inspect,hashlib
from collections import defaultdict,Counter
from statistics import median
if __package__:
    from . import budget_fresh as f,triallab as t,reuse_pq as pq
else:import budget_fresh as f,triallab as t,reuse_pq as pq
NAMES=['base','project','btmissonly','btmiss']
CLIENT={8:['1b1d084c963ba38c7ce331747b1ebf00cc3cfc562fa9ca72da653f2194ac1ba7',
          '3f9dcd596613b41bacadb7f507f3f844f3fd3d36e8628f835658bbd1a5f2989d'],
        32:['9ff2280fc83fb62701fafc93149f78f3c588bf6da2ea7195208a0028f9a62dd5',
            '76bdaa80bada7e069783fb472167356052abdc4f5b668a95b02a2828c974259b']}
DESIGN=[(8,13931,8,2,7,143,'stripe','fntf'), (32,13931,8,2,7,143,'stripe','fntf'),
        (32,16381,3,23,11,431,'runs','bfnb'), (8,16381,3,23,11,431,'runs','bfnb'),
        (8,17789,13,121,43,829,'runs','nbmb'),(32,17789,13,121,43,829,'runs','nbmb')]
MODES=('custom','generic','auto')
QUERIES={'eq':'a=$1','any':'a=ANY(ARRAY[$1])'}
def jobs():
    for j,(b,n,d,k,e,m,placement,pattern)in enumerate(DESIGN):
        for fresh in (j%2,1-j%2):
            tag=f'p{j}-analyze{fresh}'
            order=NAMES[j%4:]+NAMES[:j%4]
            p=dict(n=n,distinct=d,width=985,extra=True,mode='custom')
            yield tag,dict(tag=tag,block=b,p=p,tenants=k,edge=e,medium=m,placement=placement,
             pattern=pattern,order=order+order[::-1],fresh=fresh,pair=j,client=CLIENT[b])
def keys(q):return [*f.args(q),('known','old1'.ljust(985,'x'),1,1)]
def render(q):
    setup=f.load(q)+('ANALYZE t;\n'if q['fresh']else'')
    p=['SET random_page_cost = 4;'];w=p.copy();pl=[];wl=[]
    for mode in MODES:
        st='SET plan_cache_mode='+('auto'if mode=='auto'else'force_'+mode+'_plan')+';'
        p.append(st);w.append(st)
        for form,pred in QUERIES.items():
            text='SELECT id FROM t WHERE '+pred+' AND id=$2'
            p.append('PREPARE probe(text,bigint) AS '+text+';')
            w.append('!'+text)
            for i in range(7):
                for name,key,ident,n in keys(q)[::1-2*(i%2)]:
                    if i<3:
                        p.append(f"EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) EXECUTE probe('{key}',{ident});")
                        pl.append(['plan',mode,form,name,i,n])
                    w.append(f'?{key}|{ident}|{n}');wl.append(['call',mode,form,name,i,n])
            p.append('DEALLOCATE probe;')
            w+=['#','DEALLOCATE probe;'];wl.append(['use',mode,form,'',0,49])
    return setup,'\n'.join(p)+'\n--WIRE--\n'+'\n'.join(w)+'\n',pl+wl
def guest():
    src=inspect.getsource(t.guest)
    old='        raw=sql(probe)'
    assert src.count(old)==1
    src=src.replace(old,"""        exe=H/'reuse-pq'
        assert [hashlib.sha256(path.read_bytes()).hexdigest()for path in (exe,I/'lib/libpq.so')]==p['client']
        first,middle=probe.split('--WIRE--\\n')
        raw=sql(first)+run([exe],middle,timeout=125)""")
    env=dict(vars(t));exec(src,env);env['guest'](jobs,render)
def cases():
    assert pq.fingerprint()=='55b338d469a2d68e7164647bb8cbf9fe1714c98d3b40470c2791e3d84b121507'
    for tag,x in t.cases('refresh_compare',jobs,render):
        q=x['params'];z=defaultdict(list);costs=defaultdict(list);clocks={}
        for i,r in enumerate(x['parts']):
            v=r['v']
            for (typ,mode,form,key,j,n),doc in zip(x['labels'],r['plans'],strict=True):
                u=doc['Plan'];label=(v,mode,form,key)
                if typ=='use':
                    assert u['C']+u['G']==n and (mode=='auto'or u[mode[0].upper()]==n)
                    clocks[v,mode,form,i//4]=u['G']
                elif typ=='plan':
                    path,b,count=t.metric(doc)
                    assert count==n and b>0
                    if j==2:costs[label].append((path,b,u['Total Cost'],u['Node Type']))
                else:
                    assert u['n']==n and u['ns']>0
                    if j>0:z[label].append(u['ns']/1000)
        assert len(z)==len(costs)==168 and all(len(a)==12 for a in z.values())
        assert all(len(a)==2 for a in costs.values())
        yield tag,x,z,costs,clocks
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:
        for tag,x,z,c,u in cases():print(tag,len(z),sum(a[0]!=a[1]for a in c.values()))
