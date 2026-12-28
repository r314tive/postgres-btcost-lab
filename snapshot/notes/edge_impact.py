"""Observe ordinary EXPLAIN without execution, in SERIALIZABLE and READ COMMITTED."""
import sys,random
if __package__:
    from . import run_isolate as h
else:
    import run_isolate as h
s=h.s
NAMES=['base','bmshrink','bmleaf','bmturn','bmends','bmagree','bmspan']
def jobs():
    for tag,q in h.jobs():
        vs=NAMES[:];random.Random(tag+'impact').shuffle(vs)
        yield tag,dict(q,order=vs)
def render(q):return h.render(q)
def cases():
    refs={}
    for row in s.cases('edge_impact',jobs,render):
        tag,v,m,k,n,g,d,locks,bs=row
        serial=tag.endswith('-serial')
        assert [x[0]for x in d]==[n*int(v=='bmshrink')]*2
        assert len(locks)==2*int(serial and v=='bmshrink' and n>0)
        if serial and v!='bmshrink':
            key=tag,m,k
            assert refs.setdefault(key,row[4:])==row[4:]
        yield row
def report(xs):
    for level in ('serial','rc'):
        print(level)
        s.report([x for x in xs if x[0].endswith(level)],NAMES)
if __name__=='__main__':
    if '--guest'in sys.argv:s.t.guest(jobs,render)
    else:report(list(cases()))
