"""Independent local timings. Every returned bigint is checked by the client."""
import sys,inspect
if __package__:from . import tail_live as w,tail_stress as v
else:import tail_live as w,tail_stress as v
t=v.t
h=v.h
s=v.s
NAMES=v.NAMES
CLIENT=w.CLIENT
ARMS=['auto','packed','scaled','single','keep']
def jobs():
    for tag,q in v.jobs():
        yield tag,dict(q,suite='tail_client',arms=ARMS,client=CLIENT[str(q['block'])])
def render(q):
    sql,probe,labels=w.wire(q,s.args(q),s.fixture(q),v.r.control)
    return sql.replace('bt_tail_plugin','bt_tail_keep'),probe.replace('bt_tail_plugin','bt_tail_keep'),labels
def cases():
    for tag,x in t.cases('tail_client',jobs,render):yield tag,x,*w.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:w.report(list(cases()),ARMS)
