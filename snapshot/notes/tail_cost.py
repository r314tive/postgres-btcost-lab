"""Independent libpq confirmation across eight new designs and up to 257 duplicate rows."""
import sys,inspect
if __package__:from . import tail_eval as v,tail_live as w
else:import tail_eval as v,tail_live as w
t=v.t
h=v.h
s=v.s
NAMES=v.NAMES
CLIENT=w.CLIENT
ARMS=['auto','packed','keep','work17','work']
def jobs():
    for tag,q in v.jobs():
        yield tag,dict(q,suite='tail_cost',arms=ARMS,client=CLIENT[str(q['block'])])
def render(q):
    sql,probe,labels=w.wire(q,s.args(q),s.fixture(q),v.control)
    return sql.replace('bt_tail_plugin','bt_tail_work'),probe.replace('bt_tail_plugin','bt_tail_work'),labels
def cases():
    for tag,x in t.cases('tail_cost',jobs,render):yield tag,x,*w.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:w.report(list(cases()),ARMS)
