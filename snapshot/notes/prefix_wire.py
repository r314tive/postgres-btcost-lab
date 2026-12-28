"""Unforced libpq execution with each server restarted twice in mirrored order.
Time one prepared call (including fetching results) and validate every row.
"""
import random,sys,inspect,hashlib
from collections import defaultdict
from statistics import median
if __package__:from . import prefix_alias as a,prefix_confirm as conf
else:import prefix_alias as a, prefix_confirm as conf
t=a.c.t
NAMES=['base','project','btmissonly','btmiss']
CLIENT={8:['1b1d084c963ba38c7ce331747b1ebf00cc3cfc562fa9ca72da653f2194ac1ba7',
          '3f9dcd596613b41bacadb7f507f3f844f3fd3d36e8628f835658bbd1a5f2989d'],
        32:['9ff2280fc83fb62701fafc93149f78f3c588bf6da2ea7195208a0028f9a62dd5',
            '76bdaa80bada7e069783fb472167356052abdc4f5b668a95b02a2828c974259b']}
def jobs():
    for series in (conf,a):
        for tag,q in series.jobs():
            v=NAMES.copy();random.Random(tag+'mirror').shuffle(v)
            yield tag,dict(q,order=v+v[::-1],runs=35,warm=5,client=CLIENT[q['block']])
def args(q):
    p=q['p'];ident=min(p['n'],12345);w=p['width']
    if q['plate']=='alias':
        return [('probe','qqqq'.ljust(w,'x'),ident,1),('absent','wwww'.ljust(w,'x'),ident,0)]
    x=ident%p['distinct']
    key='A'+str(x).zfill(len(str(p['distinct']-1)))+hashlib.md5(str(x).encode()).hexdigest()*36
    return [('probe',key[:w],ident,1)]
def render(q):
    p=q['p'];source=a if q['plate']=='alias'else conf
    load=source.render(q)[0]+'CREATE INDEX t_by_id ON t (tenant_id, id);\n'
    cmd=["SET random_page_cost="+str(p['rpc'])+";","SET plan_cache_mode=force_"+p['mode']+"_plan;",
         '!SELECT id FROM t WHERE a=$1 AND id=$2']
    labels=[]
    for i in range(-q['warm'],q['runs']):
        keys=args(q)
        if i%2:keys.reverse()
        for kind,key,ident,n in keys:
            cmd.append(f'?{key}|{ident}|{n}');labels.append([i,kind,n])
    cmd.append('#');labels.append([0,'check',len(labels)])
    return load,'\n'.join(cmd)+'\n',labels
def guest():
    old='        raw=sql(probe)'
    src=inspect.getsource(t.guest)
    assert src.count(old)==1
    src=src.replace(old,"""        exe=H/'reuse-pq'
        assert [hashlib.sha256(path.read_bytes()).hexdigest()for path in (exe,I/'lib/libpq.so')]==p['client']
        raw=run([exe],probe,timeout=125)""")
    env=dict(vars(t));exec(src,env)
    env['guest'](jobs,render)
def cases():
    for tag,x in t.cases('prefix_wire',jobs,render):
        q=x['params'];z=defaultdict(list)
        assert q['order']==q['order'][::-1] and sorted(q['order'][:4])==sorted(NAMES)
        for j,r in enumerate(x['parts']):
            for (i,key,n),doc in zip(x['labels'],r['plans'],strict=True):
                u=doc['Plan']
                if key=='check':
                    assert u['C']+u['G']==n and u[q['p']['mode'][0].upper()]==n
                else:
                    assert u['n']==n and u['ns']>0
                    if i>=0:z[r['v'],key,j//4].append(u['ns']/1000)
        assert len(z)==len(args(q))*8 and all(len(rr)==q['runs']for rr in z.values())
        yield tag,x,z
def report(xs):
    print(NAMES)
    for plate in ('replay','confirm','alias0','alias1','absent'):
        sel=[r for r in xs if r[1]['params']['plate']==plate or r[1]['params']['plate']=='alias' and
            (plate=='absent'or plate=='alias'+str(r[1]['params']['hot']))]
        key='absent'if plate=='absent'else'probe'
        if sel:
            for half in ((0,1),(0,),(1,)):
                scores=[[median([e for j in half for e in z[v,key,j]])for v in NAMES]for _,_,z in sel]
                print(plate,half,len(sel),[round(sum(row),2)for row in zip(*scores)],
                    sum(s[3]<s[0]for s in scores),max((round(s[3]/s[0],3),r[0])for s,r in zip(scores,sel)))
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
