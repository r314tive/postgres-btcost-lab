"""Independent wire-level check for the hidden dead-entry cost."""
import sys,inspect
if __package__:from . import tail_hidden as d, tail_live as w
else:import tail_hidden as d,tail_live as w
t=d.t
h=d.h
s=d.s
NAMES=d.NAMES
CLIENT=w.CLIENT
ARMS=['auto','packed','scaled','keep','work']
def jobs():
    for tag,q in d.jobs():yield tag,dict(q,suite='invis',arms=ARMS,client=CLIENT[str(q['block'])])
def render(q):
    sql,probe,labels=w.wire(q,s.args(q),s.fixture(q),d.v.control)
    return sql.replace('bt_tail_plugin','bt_tail_work'),d.inject(q,probe.replace('bt_tail_plugin','bt_tail_work')),labels
def cases():
    for tag,x in t.cases('tail_invis',jobs,render):yield tag,x,*w.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:
        for tag,x,z,_ in cases():print(tag,[(a,round(h.price([z['warm_before',a,i]for i in range(7)]),1))for a in ARMS])
