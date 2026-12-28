"""Client-side comparison of three SQL texts. Include empty responses.
Use the same load order as the same-relation demo, outside a transaction.
"""
import random,sys,inspect
from collections import defaultdict
from statistics import median
if __package__:from . import prefix_adapt as s,prefix_wire as w
else:import prefix_adapt as s,prefix_wire as w
t=s.t
NAMES=s.NAMES
def jobs():
    for tag,q in w.jobs():
        if q['plate']!='alias':continue
        vs=NAMES.copy();random.Random(tag[:-3]+'arm').shuffle(vs)
        yield tag,dict(q,order=vs+vs[::-1],runs=25,warm=5)
def render(q):
    load=s.a.render(q)[0]
    pos=load.index('INSERT INTO t')
    load=load[:pos]+'CREATE INDEX t_by_id ON t (tenant_id, id);\n'+load[pos:].replace('VACUUM ANALYZE','ANALYZE')
    cmd=['SET random_page_cost=4;'];labels=[]
    rng=random.Random(q['tag'][:-3]+'texts')
    for mode in ('custom','generic','auto'):
        setting='auto' if mode=='auto' else f'force_{mode}_plan'
        cmd.append('SET plan_cache_mode='+setting+';')
        variants=list(s.QUERIES)
        for rep in range(-1,q['runs']//5):
            rng.shuffle(variants)
            for k in variants:
                cmd.append('!'+' '.join(s.QUERIES[k].split()))
                keys=w.args(q)
                for i in range(5):
                    if i%2==0:keys.reverse()
                    for kind,key,ident,n in keys:
                        cmd.append(f'?{key}|{ident}|{n}');labels.append([mode,k,rep,kind,n])
                cmd+=['#','DEALLOCATE probe;'];labels.append([mode,k,rep,'check',10])
    return load,'\n'.join(cmd)+'\n',labels
def cases():
    for tag,x in t.cases('prefix_choice',jobs,render):
        q=x['params'];z=defaultdict(list);counts=defaultdict(list)
        assert q['order']==q['order'][::-1] and sorted(q['order'][:2])==sorted(NAMES)
        for j,r in enumerate(x['parts']):
            for (mode,k,i,key,n),doc in zip(x['labels'],r['plans'],strict=True):
                u=doc['Plan']
                if key=='check':
                    assert u['C']+u['G']==n and (u['C']>=5 if mode=='auto'else u[mode[0].upper()]==n)
                    counts[r['v'],mode,k].append(u['G'])
                else:
                    assert u['n']==n and u['ns']>0
                    if i>=0:z[r['v'],mode,k,key,j//2].append(u['ns']/1000)
        assert len(z)==72 and all(len(rr)==q['runs']for rr in z.values())
        yield tag,x,z,counts
def table(xs,v,mode,which,halves=(0,1)):
    key='absent' if which=='absent'else'probe'
    for tag,x,z,r in xs:
        if which in ('heavy','single') and (which=='heavy')!=bool(x['params']['hot']):continue
        yield [median([e for j in halves for e in z[v,mode,k,key,j]])for k in s.QUERIES]
def report(xs):
    for v in NAMES:
        for mode in ('custom','generic','auto'):
            for which in ('single','heavy','absent','both'):
                rows=list(table(xs,v,mode,which))
                if rows:print(v,mode,which,[round(sum(rr),2)for rr in zip(*rows)],'worst R by time',
                    [round(max(row[k]/min(row)for row in rows),2)for k in range(3)])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.guest),globals());guest()
    else:report(list(cases()))
