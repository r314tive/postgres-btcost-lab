"""Real call counts in btmeter compared with the same uninstrumented PG scan."""
import sys,random
from statistics import median
from collections import defaultdict,Counter
if __package__:from . import quota_result as v
else:import quota_result as v
c=v.c
t=v.t
s=v.s
NAMES=['base','btmeter']
COUNTERS='first descents nextpage compare binsrch pages check tests advance step jump look skip skipitems before keyparts forced forced2'.split()
PLUGIN={'source':'864328d141e21156e5358425a63165dde1a6d0201fcbf6100f01e8f11b3a35a7',
        '8':'8c2d8e219770fdc2fd39354b37178ff7c61ca7d1b7ee60beab6067ae49751f5d',
        '32':'0b958bcd84a17ca4ff27fec748b93a38c8e00aa38f9b84326113c5181b2ab675'}
AUX=v.AUX.replace(' AS shape,'," AS shape,lab_leaves('t_by_id')::json AS leaves,")
def params(q):
    order=NAMES.copy();random.Random(q['tag']+'calls').shuffle(order)
    return dict(q,order=order,reps=5,arms=['a','i'],meter=PLUGIN[str(q['block'])])
def jobs():
    for tag,q in v.jobs():
        if q['stage']=='new':yield tag,params(q)
def fixture(q,load):
    return load+c.load_hook().replace('bt_bitmap','bt_tail_dm').replace(c.LIB,q['meter'])+"""
CREATE FUNCTION lab_meter(regclass) RETURNS text AS '$libdir/bt_tail_dm','lab_meter'
LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
CREATE FUNCTION lab_leaves(regclass) RETURNS text AS '$libdir/bt_tail_dm','lab_leaves'
LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
REVOKE ALL ON FUNCTION lab_meter(regclass),lab_leaves(regclass) FROM PUBLIC;
"""
def render1(q,load):
    probe,labels=v.p.batch(q)
    lines=[];z=[]
    for line in probe.splitlines():
        if line.startswith('EXPLAIN'):
            lines.append("SELECT lab_meter('t_by_id') AS empty "+r'\gset')
            lines.append(line)
            lines.append("SELECT json_build_array(json_build_object('Plan',lab_meter('t_by_id')::json));")
        else:lines.append(line)
    assert sum('json_build_array'in k for k in lines)==len(labels)
    for arm,k,i in labels:z.extend([[arm,k,i,0],[arm,k,i,1]])
    return fixture(q,load),'\n'.join(lines)+'\n',z
def render(q):return render1(q,v.fixture(q))
def shape(x):
    d=x['aux']
    leaf=d['leaves']
    assert len(leaf)==x['physical'][-1]['relpages']-2
    assert sum(r[4]for r in leaf)==x['params']['n']
    assert sum(r[5]for r in leaf)-sum(a[3]==b[2]for a,b in zip(leaf,leaf[1:]))==d['actual']
    assert all(r[0]==r[2]for r in leaf[1:])
    sep=[row[0]for row in leaf[1:]]
    counts=Counter(sep)
    assert d['shape']==str(len(sep))+' '+str(len(counts))
    pair=[(i,r0,r1)for i,(r0,r1) in enumerate(zip(sep,sep[1:]),1)if counts[r0]==counts[r1]==1]
    return (len(sep),len(counts),len(pair),sum(y-x>1 for i,x,y in pair),sum(leaf[i][4]for i,x,y in pair))
def observe(x):
    assert x['aux_query']==AUX
    shape(x)
    z=defaultdict(list)
    for part in x['parts']:
        for (arm,k,i,meter),doc in zip(x['labels'],part['plans'],strict=True):
            if not meter:u=s.h.s.measure(doc,arm,1)
            else:
                r=doc['Plan']
                if part['v']=='base':assert not r
                else:
                    assert len(r)==len(COUNTERS)
                    assert bool(sum(r))==(arm=='i')
                    u.update(zip(COUNTERS,r))
                if i>=0:z[part['v'],arm,k].append(u)
    for arm in x['params']['arms']:
        for k in range(1,len(x['params']['sizes'])+1):
            a=z['base',arm,k];b=z['btmeter',arm,k]
            assert len(a)==len(b)==x['params']['reps']
            assert len({(u['path'],u['search'],u['b'],u['cost'],u['n'])for u in a+b})==1
            assert len({tuple(u[i]for i in COUNTERS)for u in b})==1
    return z
def cases():
    for tag,x in t.cases('density_scan',jobs,render):yield tag,x,observe(x)
def report(xs):
    print('tag  m g pairs gap mass  b usec  '+ ' '.join(COUNTERS))
    for tag,x,z in xs:
        u=z['btmeter','i',2][0]
        print(tag,*shape(x),u['b'],round(median(w['us']for k in range(1,9)for w in z['base','i',k])),*[u[i]for i in COUNTERS])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,AUX)
    else:report(list(cases()))
