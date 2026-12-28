"""Vary prefix width in sparse and dense tails of the same population."""
import sys
if __package__:from . import density_scan as d,density_fresh as f
else:import density_scan as d,density_fresh as f
t=d.t
NAMES=d.NAMES
def jobs():
    for tag,q in f.jobs():yield tag,d.params(q)
def render(q):return d.render1(q,f.fixture(q))
def cases():
    for tag,x in t.cases('density_pairs',jobs,render):yield tag,x,d.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:d.report(list(cases()))
