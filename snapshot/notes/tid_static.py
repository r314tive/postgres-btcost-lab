"""Prospective static patch contrast plus negative control and each boot."""
from statistics import median
from collections import Counter
if __package__:from . import tid_only as s,tid_effect as effects
else:import tid_only as s,tid_effect as effects
def report(xs):
    for group in ('edge','far',None):
        rr=[r for r in xs if r[1]['params']['stage']==group or (r[1]['params']['stage']!='repeat' and not group)]
        if not rr:continue
        for mode in s.u.MODES:
            a=s.table(rr,mode)
            print(group,mode,'save, 2.5/97.5%, leave-one-out, wins, worst',effects.summarize(a,rr,*s.NAMES))
            for order in [0,1]:
                half=s.u.table([r[:4] for r in rr],mode,order=order,names=s.NAMES)
                print('half',order,s.u.compare(half,*s.NAMES)[:4])
        print(group,Counter((f['base','native',k][0]['path'],f['btedgeonly','native',k][0]['path'])for *_,f in rr for k in range(1,9)))
        print('auto generic',[sum(c[v,'auto',j]*j for _,_,_,c,_ in rr for j in range(9))for v in s.NAMES])
        ratios={}
        for v in s.NAMES:
            vals=[]
            for tag,x,z,c,f in rr:
                for k in range(1,9):
                    acts=x['params']['arms'][1:]
                    t={a:median(u['us']for u in f['base',a,k])for a in acts}
                    b={a:f['base',a,k][0]['b']for a in acts}
                    a=f[v,'native',k][0]['path']
                    vals.append((t[a]/min(t.values()),b[a]/min(b.values()),tag,k,a,t[a],min(t.values())))
            ratios[v]=vals
            print(group,v,'time',max(vals),'buffers',max(vals,key=lambda x:x[1]))
        diff=sorted((b[-2]-a[-2],a,b)for a,b in zip(*ratios.values(),strict=True))
        print(group,'best/worst',diff[0],diff[-1])
    for tag,x,z,c,f in xs:
        if x['params']['stage']=='repeat':continue
        tt=s.table([(tag,x,z,c,f)],'force_custom_plan')[tag]
        print(tag,round(100*(1-tt[s.NAMES[1]]/tt[s.NAMES[0]]),2),
              [f[v,'i',1][0]['cost'] for v in s.NAMES],[''.join(f[v,'native',k][0]['path']for k in range(1,9)) for v in s.NAMES])
if __name__=='__main__':report(list(s.cases()))
