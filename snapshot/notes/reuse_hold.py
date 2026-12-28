"""Primary comparison: mux7 versus auto, sum of median costs of each 16-call episode.
Unseen data in four pairs. Neither query keys nor results enter the planner.
"""
import sys
if __package__:
    from . import reuse_mux as m,reuse_data as d
else:import reuse_mux as m,reuse_data as d
NAMES=m.NAMES
ARMS=m.ARMS
KEYS={'L':'left','R':'right','B':'bulk','E':'empty'}
def args(q):return {k:d.keys(q)[v]for k,v in KEYS.items()}
def jobs():
    for tag,q in d.jobs():
        yield tag,m.params(dict(q,suite='reuse_hold'),reps=5)
def render(q):
    return m.batch(q,d.fixture(q),args(q))
def cases():
    for tag,x in m.t.cases('reuse_hold',jobs,render):
        yield tag,x,m.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:m.t.guest(jobs,render)
    else:m.report(list(cases()))
