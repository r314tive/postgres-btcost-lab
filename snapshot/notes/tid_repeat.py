"""Recheck the outlier under two balanced, independent reboot sequences."""
import sys,inspect
from statistics import median
if __package__:from . import heap_wire as raw
else:import heap_wire as raw
u=raw.u;w=raw.w;t=raw.t
NAMES=['btstride','btheap','btstrideblend']
CASES=['twin-b32-n40960-cluster','twin-b32-n40960-spread','fresh-b32-g115-k343','fresh-b32-g2102-k21']
def jobs():
    qs=dict(raw.hp.stream())
    for i,seq in enumerate((CASES,CASES[::-1])):
        for old in seq:
            q=qs[old]
            tag=old+'-r'+str(i)
            vs=NAMES[:2][::(-1 if i else 1)]+NAMES[2:]
            yield tag,dict(u.params(q,NAMES,19,'recheck'),tag=tag,source=old,order=vs+vs[::-1])
render=raw.render
def cases():yield from u.verify('tid_repeat',jobs,render,NAMES)
def report(xs):
    for old in CASES:
        keep=[x for x in xs if x[1]['params']['source']==old]
        assert len(keep)==2
        for mode in u.MODES:
            a=u.table(keep,mode,names=NAMES)
            vals={v:median(sum(i['pe']for i in z[v,mode,r,j])for tag,x,z,c in keep for r in (0,1) for j in range(19))for v in NAMES}
            print(old,mode,[round(100*(1-d['btheap']/d['btstride']),2)for d in a.values()],round(100*(1-vals['btheap']/vals['btstride']),2))
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:report(list(cases()))
