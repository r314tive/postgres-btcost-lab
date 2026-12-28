"""Isolation level control. Run the exact planner-only workload on two snapshots."""
import sys
if __package__:
    from . import run_impact as s
else:
    import run_impact as s
NAMES=['base','bmshrink','bmisolate']
def jobs():
    for tag,q in s.jobs():
        for level in ('serial','rc'):
            key=tag+'-'+level
            yield key,dict(q,tag=key,level=level,order=NAMES if level=='serial'else NAMES[::-1])
def render(q):
    setup,probe,labels=s.render(q)
    if q['level']=='rc':
        assert probe.count('SERIALIZABLE')==9
        probe=probe.replace('SERIALIZABLE','READ COMMITTED')
    return setup,probe,labels
def cases():
    before={}
    for tag,v,m,k,n,g,d,locks,bs in s.cases('run_isolate',jobs,render):
        serial=tag.endswith('-serial')
        active=v=='bmshrink' or v=='bmisolate' and not serial
        assert [x[0]for x in d]==[n*int(active)]*2
        assert len(locks)==2*int(serial and active and n>0)
        if locks:assert sorted((i,l)for i,l,page in locks)==[('t_a','page'),('t_by_id','page')]
        ref='bmshrink'if active else 'base'
        key=tag,m,k,ref
        val=n,g,d,locks,bs
        assert before.setdefault(key,val)==val
        yield tag,v,m,k,n,g,d,locks,bs
if __name__=='__main__':
    if '--guest'in sys.argv:s.t.guest(jobs,render)
    else:
        xs=list(cases())
        for level in ('serial','rc'):
            print(level)
            s.report([x for x in xs if x[0].endswith(level)],NAMES)
