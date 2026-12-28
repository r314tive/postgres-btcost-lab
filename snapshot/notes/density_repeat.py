"""Independent paired restart without loading any path hook after observing the generic outlier."""
import sys,random,inspect
if __package__:from . import density_leafwire as l
else:import density_leafwire as l
z=l.c
t=l.t
w=l.w
NAMES=['base','btleafline']
def jobs():
    for tag,q in l.stream():
        if q['stage']!='leaf':continue
        vs=NAMES.copy();random.Random(tag+'retry').shuffle(vs)
        yield tag,dict(q,client=z.pr.CLIENT[str(q['block'])],order=vs+vs[::-1],runs=15)
def render(q):return z.pr.render(q)
def cases():yield from z.verify('density_repeat',jobs,render)
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:
        for r in z.totals(list(cases()),NAMES):print(*r)
