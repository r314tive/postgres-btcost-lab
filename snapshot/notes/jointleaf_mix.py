"""Stress automatic prepared plans for both histories and skewed workloads.
The two histories have the same multiset, then exactly the same 16 requests.
"""
import sys,random,inspect
from collections import Counter,defaultdict
from statistics import median
if __package__:from . import jointleaf_wire as u,jointleaf_edge as edge
else:import jointleaf_wire as u,jointleaf_edge as edge
p=u.p
w=u.w
t=u.t
NAMES=['base','btleafline','btjointgate','btjointprice']
SEQ={'small':'12131232'*3,'large':'86786778'*3,
     'asc':'12345678'+'16273845'*2,'desc':'87654321'+'16273845'*2}
def jobs():
    for tag,q in p.stream():
        if q['layout']in ('pile','fan'):
            yield tag,u.params(q,NAMES,7,'mix')
    for tag,q in edge.stream():yield tag,u.params(dict(q,offsets=[0]*8),NAMES,7,'mix')
def render(q):
    sql=p.fixture(q)if q['stage']=='cross'else edge.fixture(q)
    lines=['SET max_parallel_workers_per_gather=0;','BEGIN ISOLATION LEVEL REPEATABLE READ;',
           "SET LOCAL work_mem='16384kB';","SET LOCAL plan_cache_mode=auto;"]
    labels=[]
    rng=random.Random(q['tag']+'historder')
    for i in range(-1,q['runs']):
        names=list(SEQ);rng.shuffle(names)
        for name in names:
            lines+=['!SELECT id FROM t WHERE a=$1 AND id=$2']
            for pos,key in enumerate(SEQ[name],1):
                j=int(key)
                lines+=['?'+f's{j:07d}'.ljust(q['width'],'x')+'|'+str(p.ID+43*(q['offsets'][j-1]+j))+'|1']
                labels.append([i,name,pos,j])
                if pos in (8,24):
                    lines.append('#')
                    labels.append([i,name,pos,0])
            lines+=['DEALLOCATE probe;']
    return sql,'\n'.join(lines)+'\n',labels
def cases():
    assert sorted(SEQ['asc'])==sorted(SEQ['desc'])and SEQ['asc'][8:]==SEQ['desc'][8:]
    for tag,x in t.cases('jointleaf_mix',jobs,render):
        z=defaultdict(list);cnt=Counter()
        assert 'LOAD' not in x['probe']and 'lab.path'not in x['probe']
        order=x['params']['order'];n=len(NAMES)
        assert sorted(order[:n])==sorted(NAMES)and order==order[::-1]
        for b,part in enumerate(x['parts']):
            for (i,seq,j,k),doc in zip(x['labels'],part['plans'],strict=True):
                a=doc['Plan']
                if not k:
                    assert a['C']+a['G']==j and a['C']>=5
                    if i>=0:cnt[part['v'],seq,j,a['G']]+=1
                else:
                    assert a['n']==1 and a['ns']>0
                    if i>=0:z[part['v'],seq,int(b>=n),i].append(a['ns']/1000)
        assert len(z)==n*len(SEQ)*2*x['params']['runs'] and all(len(rr)==24 for rr in z.values())
        for seq in SEQ:
            for j in (8,24):
                assert len({tuple(cnt[v,seq,j,k] for k in range(j+1))for v in NAMES[:2]})==1
        yield tag,x,z,cnt
def prices(xs,seq,offset=0,half=None):
    return {t:{v:median(sum(z[v,seq,r,i][offset:])for r in ([half]if half is not None else (0,1))for i in range(x['params']['runs']))for v in NAMES}for t,x,z,c in xs}
def report(xs):
    for seq in SEQ:
        a=prices(xs,seq)
        print(seq,[round(sum(u[v]for u in a.values()),1) for v in NAMES])
        for v in NAMES[2:]:print(v,u.compare(a,'btleafline',v)[2:5])
    a,b=[prices(xs,seq,8)for seq in ('asc','desc')]
    print('tail',max((max(a[t][v],b[t][v])/min(a[t][v],b[t][v]),t,v,a[t][v],b[t][v])for t in a for v in NAMES))
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:report(list(cases()))
