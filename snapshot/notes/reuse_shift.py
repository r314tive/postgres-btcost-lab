"""Replay and counterexamples for delayed and cache-sensitive runtime selection."""
from collections import Counter
import math,sys
if __package__:
    from . import reuse_hold as v
else:import reuse_hold as v
m=v.m
h=m.h
t=m.t
PLUGIN={
  "source": "1cd05977ec9ec236e7f370d372c251eb0f595cda294b2914be6a261bc4473730",
  "8": "9bc4592e1859f6f33b9d6134efcb38697731ba6f485c81c281a6cc0382ae2fb8",
  "32": "b6722da70fe5cf70dffa85f4fbfe38b0abeab9099fe101f4b5c3bd87f0562e1b"
}
NAMES=['base']
ARMS=['auto','delay','mux7','adapt','cpu','io']
EXTRA={'adapt':22,'cpu':23,'io':24}
def params(q,seq,reps=5,arms=ARMS):
    return h.params(dict(q,hook=PLUGIN[str(q['block'])]),arms,seq,reps)
def jobs():
    for tag,q in v.jobs():
        seq={state+'_'+k:k*3 for state in ('cold','warm')for k in 'BELR'}
        yield tag,params(dict(q,suite='shift'),seq)
def control(a,j):
    if a in EXTRA:return 'force_generic_plan',EXTRA[a]
    if a=='mux7':return 'force_generic_plan',21
    if a=='mux2':return 'force_generic_plan',20
    return h.setting(a,j)
def batch(q,load,args):
    sql,probe,labels=h.batch(q,load,args,control)
    return sql.replace('bt_aware','bt_adapt'),probe.replace('bt_aware','bt_adapt'),labels
def render(q):
    return batch(q,v.d.fixture(q),v.args(q))
def observe(x):
    before=m.setting
    try:
        m.setting=control
        z=m.observe(x)
    finally:m.setting=before
    for (name,a,i,j,k,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
        if a not in EXTRA:continue
        p=doc['Plan'];u=z[name,a,i][j]
        assert p['Width Bytes']==x['params']['width']
        assert p['Unknown']==0
        assert p['Tested']==(16 if p['Low']!=p['High']and a!='cpu'else 0)
        if not j and p['Tested']:
            assert p['Resident']==(0 if name.startswith('cold') else 16)
        u.update(low=p['Low'],high=p['High'],tested=p['Tested'],hits=p['Resident'])
    return z
def cases():
    for tag,x in t.cases('reuse_shift',jobs,render):
        yield tag,x,observe(x)
def report(xs):
    m.report(xs,ARMS)
    for t,x,z in xs:
        print(t,[(k,a,z[k,a,0][0]['path'],h.median(round(z[k,a,i][0]['us'])for i in range(5)))for k in ('cold_E','warm_B')for a in ('mux7','adapt')])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
