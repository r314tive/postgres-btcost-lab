"""Unforced libpq comparison with stock and the previous two candidates."""
import sys,inspect
if __package__:from . import heap_plan as hp,jointleaf_wire as u
else:import heap_plan as hp,jointleaf_wire as u
t=hp.t
w=u.w
NAMES=['base','btstride','btstrideblend','btheap']
def jobs():
    for tag,q in hp.stream():yield tag,u.params(q,NAMES,9,'heap-fixed')
def render(q):
    _,probe,labels=u.pr.render(dict(q,layout='fan'))
    return hp.fixture(q),hp.p.keys(q,probe),labels
def cases():yield from u.verify('heap_wire',jobs,render,NAMES)
def report(xs):
    for group in ('witness','short','long','heap_twins',None):
        for block in (8,32,None):
            rr=[r for r in xs if (r[1]['params']['stage']==group if group else r[1]['params']['stage']!='witness')and (not block or r[1]['params']['block']==block)]
            if not rr:continue
            for mode in u.MODES:
                a=u.table(rr,mode,names=NAMES)
                sums=[round(sum(v[k]for v in a.values()),2)for k in NAMES]
                print(group,block,len(rr),mode,sums,u.compare(a,'btstride','btheap')[2:5])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:report(list(cases()))
