"""Replay a fixed list of large wins and residual errors from the first 55 loads.
Same setup and SQL bindings. Six restarts in mirrored order. No drops
of competitors: measure each ordinary query with libpq after EXPLAIN.
"""
import json,gzip,sys,hashlib,random,inspect
from pathlib import Path
from statistics import median
from collections import defaultdict
if __package__:from . import triallab as t,cold_widepq as pq
else:import triallab as t,cold_widepq as pq
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import wide_sweep
NAMES=['base','project','btmiss']
CLIENT={'source':'7ddccbb65f608d01982cf1e43a85c3bf195b68d7b7627c42553dd42566a6f5db',
    '8':['84c0ac256343df6870416e968f5ba56ba8886a549732996645c3e85f252d09fa','3f9dcd596613b41bacadb7f507f3f844f3fd3d36e8628f835658bbd1a5f2989d'],
    '32':['a9909d550b8522cdd3b5475cd00123c0f11e62ca8807c5c700432c0aee636529','76bdaa80bada7e069783fb472167356052abdc4f5b668a95b02a2828c974259b']}
DESIGN=[('t002632',32,50001,3,.90160469,1024,True,4,'generic','random'),
        ('t002658',8,50001,1,.179453,1025,False,1.1,'generic','random'),
        ('t002639',8,32453,3,.9340822,1021,True,1.1,'custom','random'),
        ('t002655',8,40000,20000,.04770766,1129,True,1.1,'generic','random'),
        ('t002650',32,50001,25000,.32825746,1025,True,4,'generic','sorted')]
def jobs():
    for tag,b,n,d,seed,width,vac,rpc,mode,layout in DESIGN:
        p=dict(family='wide',n=n,distinct=d,seed=seed,width=width,vacuum=vac,rpc=rpc,
               mode=mode,layout=layout,extra=False,stats='default')
        order=NAMES.copy();random.Random(tag+'wide-mirror').shuffle(order)
        yield tag,dict(tag=tag,block=b,p=p,order=order+order[::-1],warm=3,runs=13,client=CLIENT[str(b)])
def key(p):
    def md(s):return hashlib.md5(str(s).encode()).hexdigest()
    i=min(p['n'],12345);d=p['distinct'];v=i%d
    a=('A'+str(v).zfill(len(str(d-1)))+md(v)*36)[:p['width']]
    b='B'+str(i%97)+md('b'+str(i%97))*21
    c=md('c'+str(i))*21
    return a,b,c,str(i)
def render(q):
    p=q['p'];a,b,c,i=key(p)
    sql=wide_sweep.render(p)
    setup=sql[sql.index('SET random_page_cost'):sql.index('SELECT a AS qa')]
    common=[f"SET random_page_cost = {p['rpc']};",f"SET plan_cache_mode = force_{p['mode']}_plan;"]
    lines=common.copy();cmd=common.copy();labels=[];meas=[]
    for k,pred,args,types in [('full','a = $1 AND b = $2 AND c = $3',[a,b,c],'text, text, text'),
            ('any1','a = ANY(ARRAY[$1]) AND b = $2 AND c = $3',[a,b,c],'text, text, text'),
            ('prefix','a = $1 AND id = $2',[a,i],'text, bigint')]:
        if k=='prefix':
            stmt='CREATE INDEX t_by_id ON t (tenant_id, id);'
            lines.append(stmt);cmd.append(stmt)
        text='SELECT id FROM t WHERE '+pred
        assert text+';'in sql
        lines.append('PREPARE probe('+types+') AS '+text+';')
        cmd.append('!'+text)
        call='EXECUTE probe('+','.join("'"+v+"'"for v in args)+');'
        for j in range(3):
            lines.append('EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) '+call)
            labels.append(['plan',k,j])
        for j in range(-q['warm'],q['runs']):
            cmd.append('?'+'|'.join(args+[i]));meas.append(['wire',k,j])
        cmd+=['#','DEALLOCATE probe;'];meas.append(['count',k,0])
        lines.append('DEALLOCATE probe;')
    lines.append('DROP INDEX t_by_id;');cmd.append('DROP INDEX t_by_id;')
    return setup,'\n'.join(lines+['--LIBPQ--']+cmd)+'\n',labels+meas
def guest():
    src=inspect.getsource(t.guest)
    old='        raw=sql(probe)'
    assert src.count(old)==1
    src=src.replace(old,"""        exe=H/'cold-widepq'
        assert [hashlib.sha256(path.read_bytes()).hexdigest()for path in (exe,I/'lib/libpq.so')]==p['client']
        plan,wire=probe.split('--LIBPQ--\\n')
        raw=sql(plan)+run([exe],wire,timeout=125)""")
    env=dict(vars(t));exec(src,env);env['guest'](jobs,render)
def cases():
    assert CLIENT==json.loads(Path(__file__).with_name('cold_widepq.json').read_bytes()) and pq.fingerprint()==CLIENT['source']
    for tag,x in t.cases('cold_wide',jobs,render):
        q=x['params'];p=q['p']
        orig=json.loads(gzip.decompress((t.ROOT/'records'/(tag+'.json.gz')).read_bytes()))
        assert q['block']==orig['block']and p==orig['params']and x['setup']==orig['setup']
        assert sorted(q['order'][:3])==sorted(NAMES)and q['order']==q['order'][::-1]
        z=defaultdict(list)
        for j,part in enumerate(x['parts']):
            for (typ,k,i),doc in zip(x['labels'],part['plans'],strict=True):
                u=doc['Plan']
                if typ=='plan':
                    path,b,n=t.metric(doc)
                    assert n==1 and b>0
                    z[j,k,typ].append((path,b,u['Total Cost'],doc['Execution Time'],doc['Planning Time']))
                elif typ=='wire':
                    assert u['n']==1 and u['ns']>0
                    if i>=0:z[j,k,typ].append(u['ns']/1000)
                else:
                    assert typ=='count'and u['C']+u['G']==q['warm']+q['runs']
                    assert u['C'if p['mode']=='generic'else'G']==0
        yield tag,x,z,orig
def report(xs):
    for tag,x,z,orig in xs:
        print(tag)
        for k in ('full','any1','prefix'):
            print(k,[(v,z[j,k,'plan'][1][:2],round(median(z[j,k,'wire']),1))for j,v in enumerate(x['params']['order'])])
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
