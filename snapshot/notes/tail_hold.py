"""Fixed primary comparison packed/adapt. Sum medians across 8 datasets x 6 histories.
Secondary comparisons full, range, auto. Include the first planning call in all timings."""
import sys
if __package__:
    from . import tail_test as c,tail_fresh as d
else:import tail_test as c,tail_fresh as d
t=c.t
h=c.h
NAMES=c.NAMES
ARMS=['auto','generic','mux7','adapt','full','packed','range']
SEQ={'cold_rank':'RPLQQLPRPLQR','warm_rank':'RPLQQLPRPLQR','cold_empty':'ELRRMLLRMEEM',
     'warm_tiny':'LRRLLRRRLLRL','cold_bulk':'BBMLRMEELRPQ','warm_short':'LR'}
def jobs():
    for tag,q in d.jobs():yield tag,c.params(dict(q,suite='tail_hold'),SEQ,5,ARMS)
def args(q):return c.args(q,d,(20001,20000+d.DESIGN[q['pair']-1][-1][3]//2))
def render(q):return c.batch(q,d.fixture(q),args(q))
def cases():
    for tag,x in t.cases('tail_hold',jobs,render):
        assert x['aux_query']==c.AUX
        yield tag,x,c.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,c.AUX)
    else:c.report(list(cases()),ARMS)
