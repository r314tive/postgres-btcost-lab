"""Client-side validation, symmetric order on the same tables, no path hook."""
import random,sys,inspect
from statistics import median
if __package__:from . import first_plan as f,jointleaf_wire as u
else:import first_plan as f,jointleaf_wire as u
w=u.w
t=f.t
NAMES=f.BINS
PAIRS=[('btphaseprice','btfirstpeek'),('btfirstmax','btfirstpeek'),('btphaseboth','btfirstboth')]
def jobs():
    for tag,q in f.stream():yield tag,u.params(q,NAMES,7,'first-client')
def render(q):
    _,probe,labels=u.pr.render(dict(q,layout='fan'))
    return f.fixture(q),f.s.r.p.keys(q,probe),labels
def cases():
    yield from u.verify('first_wire',jobs,render,NAMES)
def report(xs):
    for stage in ['hidden','sparse','first_unseen',None]:
        rows=[z for z in xs if stage is None or z[1]['params']['stage']==stage]
        for mode in u.MODES:
            a=u.table(rows,mode,names=NAMES)
            print(stage,mode,[round(sum(s[v]for s in a.values()),1)for v in NAMES])
            if stage and mode=='force_custom_plan':
                for base,v in PAIRS:
                    lo,hi=(u.compare(u.table(rows,mode,b,names=NAMES),base,v)[2]for b in (0,1))
                    best=max(a,key=lambda t:a[t][base]-a[t][v])
                    print(v,'over',base,u.compare(a,base,v)[2:5],lo,hi,'w/o',best,u.compare({t:r for t,r in a.items()if t!=best},base,v)[2])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:report(list(cases()))
