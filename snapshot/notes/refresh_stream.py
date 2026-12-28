"""Follow actual costs through 160 rounds, with an already warm plan cache."""
import inspect,sys,json
from pathlib import Path
if __package__:
    from . import refresh_fee as fee,refresh_pq as pq
else:import refresh_fee as fee,refresh_pq as pq
r=fee.r;t=fee.t
NAMES=['base','btmiss']
CLIENT=['d7d4d0fb8ff7ce51cc7207d4254c7cc0abfe7d40a15e2f32734a9e4bc178d14a',
        '3f9dcd596613b41bacadb7f507f3f844f3fd3d36e8628f835658bbd1a5f2989d']
def jobs():
    designs=[q for _,q in r.jobs()if not q['fresh']and q['block']==8]
    for j in range(3):
        for q in designs[::1-2*(j%2)]:
            k=q['pair']
            for v in NAMES[::1-2*((j+k)%2)]:
                flip=(j+k+int(v=='btmiss'))%2
                for a in (flip,1-flip):
                    tag=f'r{j}-p{k}-{v}-a{a}'
                    yield tag,dict(q,tag=tag,client=CLIENT,order=[v],rep=j,analyze=a,rounds=160)
def render(q):
    setup=r.f.load(q)
    lines=['SET random_page_cost=4; SET plan_cache_mode=auto;']
    labels=[]
    for k,pred in zip('ab',r.QUERIES.values()):
        lines.append('!'+k+'SELECT id FROM t WHERE '+pred+' AND id=$2')
        labels.append(['prep',k,0])
    clock=">SELECT json_build_array(json_build_object('Plan',json_object_agg(name,json_build_array(custom_plans,generic_plans)))) FROM pg_prepared_statements;"
    for i in range(q['rounds']+1):
        for k in 'ab':
            for name,key,ident,n in r.keys(q)[::1-2*(i%2)]:
                lines.append(f'?{k}{key}|{ident}|{n}');labels.append([i,k,n])
        if i in (0,q['rounds']):
            lines.append(clock);labels.append(['clock','ab',i])
        if i==0 and q['analyze']:
            lines.append('@ANALYZE t;');labels.append(['fee','',0])
    return setup,'\n'.join(lines)+'\n',labels
def guest():
    env=dict(vars(fee),jobs=jobs,render=render)
    exec(inspect.getsource(fee.guest).replace("client/'horizon-pq'","client/'refresh-pq'"),env)
    env['guest']()
def cases():
    assert pq.fingerprint()=='4ba2d5666dc123c4207fd9085bd6d1ac1482a2ad898cca13606dd05bf36fc2cf'
    for tag,x in t.cases('refresh_stream',jobs,render):
        q=x['params'];f=0;z=[0]*q['rounds'];clocks=[]
        for (i,k,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            u=doc['Plan']
            if i=='fee':f=u['ns']/1000
            elif i=='clock':
                assert set(u)=={'a','b'}and all(sum(a)==7*(n+1)for a in u.values())
                clocks.append(u)
            elif i!='prep':
                assert u['n']==n and u['ns']>0
                if i:z[i-1]+=u['ns']/1000
        assert bool(f)==bool(q['analyze'])and len(clocks)==2
        yield tag,x,f,z,clocks
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:
        for tag,x,f,z,c in cases():
            print(tag,round(f),round(sum(z)+f),c[0]['a'],c[-1]['a'])
