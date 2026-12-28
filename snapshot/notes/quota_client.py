"""Independent PQexecPrepared comparison, including the first planning call."""
import sys,inspect
if __package__:from . import quota_check as d,tail_live as w
else:import quota_check as d,tail_live as w
h=d.h
s=d.s
t=d.t
NAMES=d.NAMES
CLIENT=w.CLIENT
ARMS=['auto','packed','trace','save','clip','hard','soft','hard64']
def jobs():
    for tag,q in d.jobs():yield tag,dict(q,suite='quota_client',arms=ARMS,client=CLIENT[str(q['block'])])
def wire(q,load,keys,control=d.v.control):
    setup,probe,labels=w.wire(q,keys,load,control)
    return setup.replace('bt_tail_plugin','bt_tail_qreplay'),probe.replace('bt_tail_plugin','bt_tail_qreplay'),labels
def render(q):return wire(q,d.d.fixture(q),s.args(q))
def cases():
    for tag,x in t.cases('quota_client',jobs,render):yield tag,x,*w.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:w.report(list(cases()),ARMS)
