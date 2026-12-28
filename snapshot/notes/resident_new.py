"""Frozen comparison of edges vs native on unseen tables. Primary sum of per-case median P+E.
Secondary contrasts include a no-probe subset rule and two other probe budgets."""
from contextlib import contextmanager
import sys
if __package__:
    from . import resident_core as r
else:import resident_core as r
d=r.c.h.d
NAMES=r.NAMES
DESIGN=(
    (8, 193, 212, 1, 1, True, 58351, 'hash',(3114,4391,37,5612,3781,2512,17,5,3213)),
    (32, 262, 174, 101, 2, False, 65111, 'tenant',(4507,6519,2,7789,3371,248,14,55,1207)),
    (8, 440, 611, 57, 7, True, 34501, 'bands',(7321,4421,452,3807,2711,14,61,73,1701)),
    (32, 550, 213, 11, 1, True, 47223, 'chunks',(5011,8430,41,3901,3150,1701,71,55,3911)),
    (8, 640, 277, 1, 1, False, 39071, 'i',(2414,3317,83,6254,4621,3201,18,98,4102)),
    (32, 790, 231, 235, 4, True, 38747, 'hash',(5561,1851,211,7261,8733,2151,652,171,1535)),
    (8, 908, 180, 193, 5, False, 28367, 'a',(1134,5138,12,5227,8359,1256,60,23,1999)),
    (32, 965, 531, 1, 1, True, 27013, 'hash',(5317,3687,4,2727,3611,1421,96,55,2311)),
)
STATES=['cold','hot','index','heap','half','scattered','a','i','same_a','same_i']
@contextmanager
def data():
    prev=d.DESIGN
    try:
        d.DESIGN=DESIGN
        yield
    finally:d.DESIGN=prev
def jobs():
    with data():tab=list(d.jobs())
    for tag,q in tab:
        tag='r'+tag[1:]
        yield tag,r.params(dict(q,tag=tag,order=NAMES,suite='resident_new',reps=5,
                              keys=['empty','needle','blend','bulk'],states=STATES))
def render(q):
    with data():
        return r.batch(q,d.fixture(q),d.keys(q))
def cases():
    for tag,x in r.t.cases('resident_new',jobs,render):
        yield tag,x,*r.observed(x)
if __name__=='__main__':
    if '--guest'in sys.argv:r.t.guest(jobs,render)
    else:
        for tag,x,m,z in cases():print(tag,len(z))
