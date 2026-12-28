"""Independent time check, including the two previously indistinguishable states."""
from collections import Counter,defaultdict
from statistics import median
import random,sys,inspect
if __package__:from . import jointleaf_speed as s
else:import jointleaf_speed as s
u=s.u
w=s.w
t=s.t
NAMES=['base','btleafline','btphasejump']
def stream():
    for b,L,k,width in [(8,261,47,132),(32,1051,29,148)]:
        for g in (L-1,L,L+1,L+9,2*L,2*L+1):
            ranks=[0,1,g//8,g//3,L-3,L-2,L-1,L] if g>L else [0,1,g//9,g//4,g//2,g-3,g-2,g-1]
            tag=f'fast-b{b}-k{k}-g{g}'
            q=dict(tag=tag,k=k,initial=4*k,n=g*k,width=width,block=b,layout='fan',
                   arms=['native','a','i'],sizes=[310]*8,hook=s.j.d.c.LIB,hook_build=s.j.d.c.BUILD,L=L,per=g,ranks=ranks,
                   offsets=[i*k-j for j,i in enumerate(ranks)])
            yield tag,s.j.r.p.v.params(q,'jump')
    for tag,q in s.m.edge.stream():yield tag,dict(q,offsets=[0]*8)
def jobs():
    for tag,q in stream():yield tag,u.params(q,NAMES,11,'fast')
render=s.render
def cases():
    for tag,x in t.cases('phase_fast',jobs,render):
        z=defaultdict(list);cnt=Counter()
        for b,part in enumerate(x['parts']):
            for (i,mode,k),doc in zip(x['labels'],part['plans'],strict=True):
                a=doc['Plan']
                if not k:
                    assert a['C']+a['G']==8 and (a['C']==8 if mode=='force_custom_plan'else a['G']==8 if mode=='force_generic_plan'else a['C']>=5)
                    if i>=0:cnt[part['v'],mode,a['G']]+=1
                else:
                    assert a['n']==1 and a['ns']>0
                    if i>=0:z[part['v'],mode,b//len(NAMES),i].append(dict(k=k,pe=a['ns']/1000))
        assert len(z)==len(NAMES)*3*2*x['params']['runs'] and all(len(rr)==8 for rr in z.values())
        for k in range(9):assert len({cnt[v,'auto',k]for v in NAMES})==1
        yield tag,x,z,cnt
def report(xs):
    for stage in ['jump','edges',None]:
        for mode in u.MODES:
            a=u.table([r for r in xs if stage is None or r[1]['params']['stage']==stage],mode,names=NAMES)
            print(stage,mode,[round(sum(s[v]for s in a.values()),1)for v in NAMES],u.compare(a,'btleafline','btphasejump')[2:5])
    for tag,x,z,_ in xs:
        if x['params'].get('per')!=x['params'].get('L',0)+1:continue
        for k in [7,8]:
            print(tag,k,[round(median(next(u['pe']for u in rr if u['k']==k)for (v1,m,b,i),rr in z.items()if v==v1 and m=='force_generic_plan' and rr[0]['k']!=k),1)for v in NAMES])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:report(list(cases()))
