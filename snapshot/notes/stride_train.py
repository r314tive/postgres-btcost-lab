"""Calibrate warm index prices on short series and check miss-loop timing."""
import sys,random
from statistics import median
if __package__:from . import stride_plan as s
else:import stride_plan as s
t=s.t
d=s.d
NAMES=['base','btleafline','btphasejump','btstride']
SELECT=(4,24,48,96,160,256)
def jobs():
    for tag,q in s.stream():
        if q['per'] in SELECT:
            order=NAMES.copy();random.Random(tag+'train').shuffle(order)
            yield tag,dict(q,order=order,reps=9)
def render(q):
    probe,labels=s.p.p.batch(q)
    return s.fixture(q),s.p.keys(q,probe),labels
def cases():
    for tag,x in t.cases('stride_train',jobs,render):
        z=s.f.s.p.observe(x)
        for k in range(1,9):
            for arm in x['params']['arms']:
                assert len({(z[v,k,arm][0]['path'],z[v,k,arm][0]['cost'])for v in NAMES})==1
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        def mid(v,k,arm):return median(u['us'] for u in z[v,k,arm])
        print(tag,[median(mid(v,k,'i') for k in range(1,9)) for v in NAMES],
              [mid('btstride',k,'i') for k in range(1,9)])
    for b in (8,32):
        for k in range(1,9):
            print(b,k,[(a,median(z['base',k,a][0]['cost'] for _,x,z in xs if x['params']['block']==b),
                    median(u['us'] for _,x,z in xs if x['params']['block']==b for v in NAMES for u in z[v,k,a]))for a in ['a','ba']])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
