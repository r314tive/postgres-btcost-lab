"""Measured work to the first match, skipped prefix and produced batches in a real AM."""
import sys
from statistics import median
from collections import defaultdict, Counter
if __package__:from . import tail_stale as s
else:import tail_stale as s
t=s.t
h=s.h
NAMES=['btquota']
PLUGIN={'source':'23747070a10864961429ab205809962392011bcb8c6286ead8c9e5f3508fb087',
        '8':'4953a8373cab78f1ca847d542dc91d08e3f488e4789785c9422ac258cb1c86b5',
        '32':'8c355b1350c060f77ed2eeed55ed6067c285653b5637d22784a11e7499581c5a'}
ROUTE={'a':1,'i':2,'packed':26,'work':32,'physical':34,'trace':35,'s16':36,'q16':37,
       's64':38,'q64':39,'s192':40,'q192':41,'s1':42,'q1':43}
ARMS=['auto','a','i','packed','physical','trace','s1','q1','s16','q16','s64','q64','s192','q192']
SEQ={'cold_mix':'CEXYHNU','warm_mix':'CEXYHNU','warm_skew':'XEXYYUE'}
def edit(txt):return s.edit(txt).replace('bt_tail_guard','bt_tail_qbase')
def control(a,j):return ('force_generic_plan',ROUTE[a])if a in ROUTE else h.setting(a,j)
def params(q):return dict(q,hook=PLUGIN[str(q['block'])],order=NAMES)
def jobs():
    for b,k,w,small in [(8,1,152,711),(32,13,300,1581),(8,73,200,2700),(32,111,200,5681),(8,333,92,7609)]:
        tag=f'pilot-b{b}-k{k}'
        q=s.params(tag,b,k,w,11216,8600,small,490,'mix','quota',SEQ,5,ARMS)
        yield tag,params(q)
def render(q):
    sql,probe,labels=h.batch(q,s.fixture(q),s.args(q),control)
    return edit(sql),edit(probe),labels
def row(p,doc,k,a):
    u=dict(k=k,n=p['Actual Rows'],pe=round(1000*(doc['Planning Time']+doc['Execution Time'])),
           us=round(1000*doc['Execution Time']),b=h.s.c.B(p),reads=p['Shared Read Blocks'],
           bp=p.get('Probe blocks',0),plan_b=sum(doc.get('Planning',{}).get('Shared '+v+' Blocks',0)
                  for v in ('Hit','Read')),path=t.metric(doc)[0])
    if p['Node Type']=='Custom Scan':
        u.update(path=h.s.c.ACT[p['Selected']],x=p['A estimate'],y=p['I estimate'],D=p['Groups'],
                 before=p['Before'],i=p['First TIDs'],j=p['Second TIDs'],runs=p['Runs'],lim=p['Limit'],
                 target=p['Target'],done=p['Finished'])
        for col,f in [('All','q'),('A','aq')]:
            u[f]=[p[col+' '+field]for field in ('Quota','Counted','Strict','Stopped','Starts','Siblings',
                                            'Batches','Items','Meta','Consumed','First cost','Last batch')]
    return u
def observe(x,route=ROUTE):
    z=defaultdict(list)
    for (name,a,i,j,k,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
        p=doc['Plan']
        assert p['Actual Rows']==n and p['Actual Loops']==1 and doc['NG']+doc['NC']==j+1
        if a!='auto':assert doc['Origin']=='G'and doc['Built']==1
        assert (p['Node Type']=='Custom Scan')==(route.get(a,0)>=20)
        u=row(p,doc,k,a)
        if a in ('a','i'):assert u['path']==('t_a'if a=='a'else 't_by_id')
        mode=route.get(a,0)
        if 35<=mode<=43:
            q=u['q'];bound={'1':1,'16':16,'64':64,'192':192}.get(a[1:],0)
            assert q[0]==bound and q[2]==int(a.startswith('q'))
            assert u['before']==1 and u['x']==u['y']==1
            if q[2]:assert q[1]<=q[0]
            if q[3]:assert u['path']=='a' and q[1]>=bound>0
            else:
                assert u['path']==('i'if 0<=u['j']<u['lim']else 'a')
                assert u['i']>=0
            assert u['bp']>=q[1]>0
        assert len(z[name,a,i])==j
        z[name,a,i].append(u)
    return z
def cases():
    for tag,x in t.cases('quota_trial',jobs,render):yield tag,x,observe(x)
def report(xs,arms=ARMS):
    rows=list(h.episodes(xs))
    for k in list(xs[0][1]['params']['seq'])+['all']:
        print('time',k,[(a,round(sum(h.price(d[a])for _,name,d in rows if k=='all'or name==k),1))for a in arms])
    for tag,x,z in xs:
        print(tag,[(u['k'],u['D'],u['path'],u['i'],u['j'],u['q'][1],u['q'][4],u['q'][7],u['q'][10],
                     u['aq'][1],u['aq'][7],u['b'])for u in z['warm_mix','trace',0][:5]])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
