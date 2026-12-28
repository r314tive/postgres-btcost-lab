"""Unseen multiplicities, fresh analysis vs stale and skewed tenant populations."""
import random,sys
if __package__:
    from . import batch as h,batch_data as d
else:
    import batch as h,batch_data as d
c,t=h.c,h.t
NAMES=['base','bmguard','bmrare',*h.PRIMARY]
def jobs():
    for tag,q in d.jobs():
        vs=NAMES[:];random.Random(tag).shuffle(vs)
        yield tag,dict(c.params(q),suite='stale'if q['stale']else 'fresh',order=vs)
def render(q):
    return d.fixture(q)+c.load_hook(),*h.trace(*c.sql(q,d.keys(q)))
def cases():
    for tag,x in t.cases('batch_test',jobs,render):
        z=h.summary(x)
        h.annotate(z,z)
        yield tag,x,z
if __name__=='__main__':
    if '--guest'in sys.argv:h.guest(jobs,render)
    else:h.report(list(cases()),('native','generic'))
