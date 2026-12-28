"""Real libpq across HOT redirection and post-update deletion."""
import sys,inspect
if __package__:from . import quota_client as p,quota_hot as v
else:import quota_client as p,quota_hot as v
w=p.w
t=p.t
h=p.h
NAMES=v.NAMES
CLIENT=p.CLIENT
ARMS=['auto','trace','save','clip','hard','soft','hard64']
def jobs():
    for tag,q in v.jobs():yield tag,dict(q,suite='quota_hotwire',arms=ARMS,client=CLIENT[str(q['block'])])
def render(q):
    sql,probe,labels=p.wire(q,v.fixture(q),v.keys(q))
    return sql,v.inject(q,probe),labels
def cases():
    for tag,x in t.cases('quota_hotwire',jobs,render):yield tag,x,*w.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:w.report(list(cases()),ARMS)
