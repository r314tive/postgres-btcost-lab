"""Warm latency controls on exact independence, without the path hook or DEBUG."""
from collections import defaultdict
from statistics import median
import random,sys
if __package__:
    from . import run_limits as s
else:
    import run_limits as s
NAMES=['base','bmshrink','bmfrechet']
t,c=s.t,s.c
def jobs():
    for tag,q in s.jobs():
        if q['suite']=='back':continue
        vs=NAMES[:];random.Random(tag+'chrono').shuffle(vs)
        yield tag,dict(tag=tag,dedup=q['dedup'],suite=q['suite'],block=q['block'],order=vs+vs[::-1],reps=9)
def render(q):
    ops=('native',)
    return s.setup(q),*c.sql(q,{'both':("'x',42",60000)},actions=ops,mem=(16384,),hook=False,reps=q['reps'])
def cases():
    before={tag:z for tag,x,z in s.cases()}
    for tag,x in t.cases('run_speed',jobs,render):
        rows=defaultdict(list)
        for part in x['parts']:
            v=part['v']
            old=before[tag][v,16384,'both','native']
            for doc in part['plans']:
                r=c.read(doc)
                assert (r['path'],r['b'],r['n'])==(old['path'],old['b'],60000)
                assert doc['Planning Time']>=0 and doc['Execution Time']>0
                rows[v].append((doc['Planning Time'],doc['Execution Time']))
        assert all(len(rows[v])==2*x['params']['reps'] for v in NAMES)
        yield tag,rows
def report(xs):
    for tag,rows in xs:
        print(tag,*( (v,round(median(p for p,e in rows[v]),3),round(median(e for p,e in rows[v]),3),
                  round(median(p+e for p,e in rows[v]),3))for v in NAMES))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
