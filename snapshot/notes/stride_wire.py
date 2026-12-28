"""PQexecPrepared on each unchanged short and skewed table, no forcing."""
import sys,inspect
if __package__:from . import stride_test as s,jointleaf_wire as u
else:import stride_test as s,jointleaf_wire as u
t=s.t
w=u.w
NAMES=s.BINS
def jobs():
    for tag,q in s.stream():yield tag,u.params(q,NAMES,9,'client-slope')
def render(q):
    _,probe,labels=u.pr.render(dict(q,layout='fan'))
    return s.fixture(q),s.s.p.keys(q,probe),labels
def cases():
    yield from u.verify('stride_wire',jobs,render,NAMES)
def group(q):
    return q['layout']if q['stage']=='stride_mixed'else q['stage']
def report(xs):
    for gp in ('anchor','short','mix','cluster',None):
        data=[r for r in xs if (group(r[1]['params'])==gp if gp else group(r[1]['params'])!='anchor')]
        for mode in u.MODES:
            a=u.table(data,mode,names=NAMES)
            print(gp,mode,[round(sum(s[v]for s in a.values()),1)for v in NAMES])
            if gp is None and mode!='force_generic_plan':
                for base in NAMES[:3]:
                    for v in NAMES[3:]:
                        print(base,v,u.compare(a,base,v)[2:5])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:report(list(cases()))
