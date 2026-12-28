"""Charge initialization work separately from the root executor instrumentation."""
import sys
from collections import defaultdict
if __package__:from . import tail_stale as s
else:import tail_stale as s
t=s.t
h=s.h
NAMES=s.NAMES
PLUGIN={'source':'91f61d91962013400632f02d311ffcd0feb2e0e279d77cfb8f0044bf6793ad17',
        '8':'ce04657a0d8db1dfb6740a0e3a7b5331d11e1e538718cd2ba6ed55a88d35885f',
        '32':'70e2aa72e88a5de8e4599f9127f8ceb2f843cc1ba2253815f44d76079faa6236'}
ROUTE=dict(s.ROUTE,single=30,keep=31)
ARMS=['auto','a','i','packed','fixed','scaled','single','keep']
def jobs():
    for tag,q in s.jobs():yield tag,dict(q,suite='retain',hook=PLUGIN[str(q['block'])],arms=ARMS)
def control(a,j):return ('force_generic_plan',ROUTE[a])if a in ROUTE else h.setting(a,j)
def edit(txt):return s.edit(txt).replace('bt_tail_guard','bt_tail_keep')
def render(q):
    sql,probe,labels=h.batch(q,s.fixture(q),s.args(q),control)
    return edit(sql),edit(probe),labels
def verify(q,p,k,a):
    x,y,_=s.groups(q)[k]
    initial=p['Before'];i=p['First TIDs'];j=p['Second TIDs'];cap=p['Cap']
    assert initial in (1,2)
    assert cap=={'packed':0,'fixed':17}.get(a,17+8*(q['k']-1))
    if cap:
        assert i==min((x,y)[initial-1],cap),(p,k,x,y)
        assert j==(min((x,y)[2-initial],17)if i==cap and a!='single' else -1)
        assert p['Selected']==(3-initial if i==cap and j<17 else initial)
        assert p['Probe blocks']>0
    else:assert i==j==-1 and p['Probe blocks']==0
    done=p['Finished']
    assert done==int(a=='keep' and 0<=j<17)
    assert 0<=p['Retained']<=16
    if done:assert p['Retained']==p['Actual Rows'] and not p.get('Plans')
    else:
        [ch]=p['Plans']
        assert ch['Actual Rows']==p['Actual Rows']
        assert ch['Index Name']==('t_a'if p['Selected']==1 else 't_by_id')
    return dict(pre=initial,first=i,second=j,cap=cap,bp=p['Probe blocks'],done=done,path='ai'[p['Selected']-1])
def observe(x):
    z=defaultdict(list)
    q=x['params']
    for (name,a,i,j,k,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
        p=doc['Plan'];code=doc['Origin'];mux=p['Node Type']=='Custom Scan'
        assert p['Actual Rows']==n and p['Actual Loops']==1 and doc['NG']+doc['NC']==j+1
        assert mux==(ROUTE.get(a,0)>=20)
        u=dict(k=k,n=n,pe=round(1000*(doc['Planning Time']+doc['Execution Time'])),
               b=s.m.s.c.B(p),bp=0,done=0)
        if a!='auto':assert code=='G' and doc['VersionG']==doc['Built']==1
        if mux:
            assert (p['A estimate'],p['I estimate'],p['Groups'])==(1,1,q['k'])
            u.update(verify(q,p,k,a))
        else:
            u.update(path=t.metric(doc)[0])
            if a in ('a','i'):assert u['path']==('t_a'if a=='a' else 't_by_id')
        assert len(z[name,a,i])==j
        z[name,a,i].append(u)
    return z
def cases():
    for tag,x in t.cases('tail_retain',jobs,render):yield tag,x,observe(x)
def report(xs,arms=ARMS):
    rows=list(h.episodes(xs))
    for k in list(xs[0][1]['params']['seq'])+['all']:
        print('time',k,[(a,round(sum(h.price(d[a])for _,name,d in rows if k=='all'or name==k),1))for a in arms])
    for tag,x,z in xs:
        for a in ('packed','scaled','single','keep'):
            print(tag,a,[(u['k'],u['path'],u['bp'],u['b'],u['pe'])for key in ('warm_flip','warm_edge') for u in z[key,a,0][:3]])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
