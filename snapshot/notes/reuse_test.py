"""Follow-up. Primary contrast: adapt vs mux7 on the sum of all episode medians.
Same mixes with cold and warm starts, plus alternating left/right and warmup shift.
"""
import sys
if __package__:
    from . import reuse_shift as a,reuse_fresh as d
else:import reuse_shift as a,reuse_fresh as d
m=a.m
v=a.v
t=a.t
ARMS=['auto','custom','generic','delay','mux7','adapt','cpu','io']
NAMES=a.NAMES
SEQ={'cold_mixed':'MLRMEELRBBMR','warm_mixed':'MLRMEELRBBMR',
     'cold_empty':'ELRRMLLRMEEM','warm_empty':'ELRRMLLRMEEM',
     'tiny':'LRRLLRRRLLRL','cold_wide':'BBBLRMLRLLRE'}
KEYS=dict(v.KEYS,M='mid')
def jobs():
    for tag,q in d.jobs():
        yield tag,a.params(dict(q,suite='reuse_test'),SEQ,reps=5,arms=ARMS)
def args(q):return {k:d.keys(q)[v]for k,v in KEYS.items()}
def render(q):
    return a.batch(q,d.fixture(q),args(q))
def cases():
    for tag,x in t.cases('reuse_test',jobs,render):
        yield tag,x,a.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:m.report(list(cases()),ARMS)
