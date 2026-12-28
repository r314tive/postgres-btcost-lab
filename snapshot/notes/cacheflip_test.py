"""New panels with native automatic traces and distinct generic PREPAREs."""
import sys
if __package__:from . import cacheflip_core as c,cacheflip_stress as g
else:import cacheflip_core as c,cacheflip_stress as g
NAMES=c.NAMES
def jobs():
    for tag,q in g.stream():yield tag,c.sample(q)
def render(q):return c.render(q,g.fixture(q),clean=True)
def cases():yield from c.cases('cacheflip_test',jobs,render)
if __name__=='__main__':
    if '--guest'in sys.argv:c.run(jobs,render)
    else:c.report(list(cases()))
