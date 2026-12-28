"""Previously seen tables, new long histories. Keep apart from transfer."""
import sys
if __package__:from . import cacheflip_core as c
else:import cacheflip_core as c
NAMES=c.NAMES
KEEP=['only-b8-d1-x0','only-b8-d1-x1','only-b8-d2-x0','only-b8-d4-x0',
      'only-b32-d1-x0','only-b32-d1-x1','only-b32-d2-x0','only-b32-d4-x0']
def jobs():
    for tag,q in c.s.jobs():
        if tag in KEEP:yield tag,c.sample(q)
def render(q):return c.render(q,c.s.render(q)[0])
def cases():
    if __package__:from . import cacheflip_ref as ref
    else:import cacheflip_ref as ref
    yield from c.cases('cacheflip_anchor',jobs,render,{tag:(x,z)for tag,x,z in ref.cases()})
if __name__=='__main__':
    if '--guest'in sys.argv:c.run(jobs,render)
    else:c.report(list(cases()))
