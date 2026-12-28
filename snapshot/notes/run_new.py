"""Post-design paired order reversal with independently collected physical addresses."""
import sys,random
from collections import Counter
if __package__:
    from . import run_data as d,run_heap as rh
else:
    import run_data as d,run_heap as rh
p,c,t=rh.p,rh.c,rh.t
NAMES=['base','bmshrink','bmdual',*rh.NAMES,'bmfrechet']
AUX="""SELECT json_agg(ARRAY[split_part(substr(ctid::text,2),',',1)::int,
                 rtrim(split_part(ctid::text,',',2),')')::int,tenant_id,left(a,7)::int,((id-6500000)/29)::int]
                 ORDER BY ctid) AS tids FROM t WHERE id<=6501189 OR left(a,7)::int<=41"""
def jobs():
    for tag,q in d.jobs():
        vs=NAMES[:];random.Random(tag+'order').shuffle(vs)
        yield tag,dict(c.params(q),suite='stale'if q['stale']else 'fresh',order=vs)
def render(q):
    return d.fixture(q)+c.load_hook(),*rh.h.trace(*c.sql(q,d.keys(q)))
def streams(tids,g,i):
    a=[(b,o)for b,o,j,k,m in tids if k==g]
    it=[(b,o)for j,b,o in sorted((j,b,o)for b,o,j,k,m in tids if m==i)]
    return dict(a=a,i=it)
def measure(stream):
    pages={b for b,o in stream}
    runs=sum(pos==0 or stream[pos-1][0]!=b for pos,(b,o) in enumerate(stream))
    return runs,len(pages)
def cases():
    for tag,x in t.cases('run_new',jobs,render):
        assert x['aux_query']==AUX
        z=rh.summary(x)
        rh.h.annotate(z,z)
        tids=x['aux']['tids']
        q=x['params']
        assert len(tids)==len({(b,o)for b,o,*_ in tids})==3*q['n']
        for k,g,i,n in d._arguments(q):
            seq=streams(tids,g,i)
            assert len(set(seq['a'])&set(seq['i']))==n
            for m in c.MEM:
                for arm in 'ai':
                    bm=z['base',m,k,'b'+arm]
                    regular=z['base',m,k,arm]
                    R,D=measure(seq[arm])
                    assert bm['heap']==D and bm['ix'][0][1]==len(seq[arm])
                    assert regular['b']==R+bm['ix'][0][0],(tag,m,k,arm,regular['b'],R,bm)
        yield tag,x,z
def report(xs):
    p.table(xs,names=NAMES)
    for suite in ('fresh','stale'):
        for m in c.MEM:
            p.table(xs,(suite,m),lambda r:r['suite']==suite and r['m']==m,NAMES)
    p.changes(xs,'bmrange')
if __name__=='__main__':
    if '--guest'in sys.argv:rh.guest(jobs,render,AUX)
    else:report(list(cases()))
