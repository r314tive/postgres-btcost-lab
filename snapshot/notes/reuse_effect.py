"""Independent libpq replication and three cache interventions after the first eight calls."""
from collections import defaultdict,Counter
from statistics import median
import random,sys,inspect
if __package__:
    from . import reuse_wire as w,reuse_order as o
else:import reuse_wire as w,reuse_order as o
t=o.t
m=o.m
v=o.v
NAMES=o.NAMES
ARMS=['auto','custom','generic','mux7','auto7','discard','analyze','reprepare']
def jobs():
    for tag,q in o.jobs():
        yield tag,dict(q,suite='wire_effect',arms=ARMS,reps=9,client=w.CLIENT[str(q['block'])])
def render(q):
    sql,probe,labels=w.render(q)
    lines=[];labs=[]
    it=iter(labels)
    for line in probe.splitlines():
        if line.startswith('?'):
            lab=next(it);name,a,i,j,k,n=lab
            if j==8:
                # The intervening commands do not execute the prepared SELECT.
                lines+=['SET LOCAL lab.path=0;','#']
                labs.append([name,a,i,'intermediate'])
                if a=='discard':lines+=['DISCARD PLANS;']
                if a=='analyze':lines+=['ANALYZE t;']
                if a=='reprepare':
                    lines+=['DEALLOCATE probe;','!SELECT id FROM t WHERE a=$1 AND id=$2']
                lines+=[f'SET LOCAL lab.path={m.setting(a,j)[1]};']
            labs.append(lab)
        elif line=='#':labs.append(next(it))
        lines.append(line)
    assert next(it,None) is None
    return sql,'\n'.join(lines)+'\n',labs
def cases():
    for tag,x in t.cases('reuse_effect',jobs,render):
        z=defaultdict(list);counts={}
        for lab,doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            name,a,i,j=lab[:4];u=doc['Plan']
            if isinstance(j,str):
                assert u['C']+u['G']==(8 if j=='intermediate'else 36 if a=='reprepare'else 44)
                counts[name,a,i,j]=u
            else:
                assert u['n']==lab[-1] and u['ns']>0 and len(z[name,a,i])==j
                z[name,a,i].append(round(u['ns']/1000,3))
        yield tag,x,z,counts
def study(x,z,w):
    for name in x['params']['seq']:
        for a in ARMS:
            ts=[sum(z[name,a,i][8:]) for i in range(9)]
            print(name,a,round(median(ts),1),round(min(ts),1),round(max(ts),1),
                  Counter((w[name,a,i,'intermediate']['G'],w[name,a,i,'check']['G']) for i in range(9)))
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.guest),globals());guest()
    else:study(*next(cases())[1:])
