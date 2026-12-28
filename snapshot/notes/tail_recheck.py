"""Price the protection via PQexecPrepared, including crossover on the previous eight designs."""
import sys,inspect
if __package__:from . import tail_final as f,tail_live as w
else:import tail_final as f,tail_live as w
t=f.t
h=f.h
s=f.s
NAMES=f.NAMES
CLIENT=w.CLIENT
ARMS=f.ARMS
def jobs():
    for src in (f,f.v):
        for tag,q in src.jobs():
            b=str(q['block'])
            yield tag,dict(q,suite='physical_live',arms=ARMS,client=CLIENT[b],hook=f.PLUGIN[b])
def render(q):
    sql,probe,labels=w.wire(q,s.args(q),s.fixture(q),f.control)
    if 'hidden'in q:probe=f.d.inject(q,probe)
    return sql.replace('bt_tail_plugin','bt_tail_physical'),probe.replace('bt_tail_plugin','bt_tail_physical'),labels
def cases():
    for tag,x in t.cases('tail_recheck',jobs,render):yield tag,x,*w.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:
        xs=list(cases())
        for tag,x,z,_ in xs[:8]:print(tag,[(a,round(h.price([z['warm_before',a,i]for i in range(7)]),1))for a in ARMS])
        w.report(xs[8:],ARMS)
