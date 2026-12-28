"""Client times on the 16 regular decision cases and four retained stress controls."""
import random,sys,inspect
from statistics import median
if __package__:from . import phase_decide as s,jointleaf_wire as u
else:import phase_decide as s,jointleaf_wire as u
NAMES=s.BINS
w=u.w
t=s.t
def jobs():
    for tag,q in s.stream():yield tag,u.params(q,NAMES,9,'price')
def render(q):
    _,probe,labels=u.pr.render(dict(q,layout='fan'))
    probe=s.keys(q,probe)
    return s.fixture(q),probe,labels
def cases():
    for tag,x,z,c in u.verify('phase_wire',jobs,render,NAMES):
        for k in range(9):assert c['base','auto',k]==c['btphasejump','auto',k]
        yield tag,x,z,c
def report(xs):
    for stage in ['regular','edges',None]:
        rows=[z for z in xs if stage is None or z[1]['params']['stage']==stage]
        for mode in u.MODES:
            a=u.table(rows,mode,names=NAMES)
            print(stage,mode,[round(sum(s[v]for s in a.values()),1)for v in NAMES])
            if stage and mode!='force_generic_plan':
                for base,v in [('base','btphaseprice'),('btphasejump','btphaseboth'),('btphasejump','btphasegate')]:
                    lo,hi=(u.compare(u.table(rows,mode,b,names=NAMES),base,v)[2]for b in (0,1))
                    best=max(a,key=lambda t:a[t][base]-a[t][v])
                    print(v,u.compare(a,base,v)[2:5],lo,hi,'w/o',best,u.compare({t:r for t,r in a.items()if t!=best},base,v)[2])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:report(list(cases()))
