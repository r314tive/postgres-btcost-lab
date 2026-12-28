"""Index candidates retained after an uncommitted delete in our own backend."""
import random,sys
if __package__:
    from . import batch as h
else:
    import batch as h
c,t,ld=h.c,h.t,h.pt.ld
NAMES=['base','bmfloor','bmpivot','bmcharge','bmweight']
def jobs():
    for tag,q in ld.jobs():
        vs=NAMES[:];random.Random(tag).shuffle(vs)
        yield tag,dict(c.params(q),suite=q['stage'],order=vs)
def render(q):
    args={k:(f"rpad('{g:06d}',{q['width']},'q'),{i}",n) for k,g,i,n in ld.KEYS}
    body,labels=c.sql(q,args)
    lines=ld.render(q)[1]
    verification=lines.split('SET LOCAL plan_cache_mode')[0].replace('BEGIN;','',1)
    assert 'AS data_ok' in verification and ('DELETE FROM t' in verification)==(q['stage']=='retained')
    needle='BEGIN ISOLATION LEVEL REPEATABLE READ;'
    body=body.replace(needle,needle+'\n'+verification)
    return ld.fixture(q)+c.load_hook(),*h.trace(body,labels)
def cases():
    for tag,x in t.cases('pivot_mvcc',jobs,render):
        z=h.summary(x)
        h.annotate(z,z)
        for k,g,i,n in ld.KEYS:
            for m in c.MEM:
                act=z['base',m,k,'ba']['ix'][0][1]
                if k=='target':assert act==(1 if x['params']['stage']=='cleanup' else 4500)
                if k in ('gone','crossed'):assert act==(0 if x['params']['stage']=='cleanup'else 4500)
        yield tag,x,z
if __name__=='__main__':
    if '--guest'in sys.argv:h.guest(jobs,render)
    else:h.report(list(cases()))
