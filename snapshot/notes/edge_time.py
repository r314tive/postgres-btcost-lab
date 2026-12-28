"""Unforced warm checks of the physical twins and one compact run."""
from statistics import median
from collections import defaultdict
import sys,random
if __package__:
    from . import edge_fence as f,edge_truth as b
else:
    import edge_fence as f,edge_truth as b
c,t=f.c,f.t
NAMES=['base','bmshrink','bmturn','bmspan','bmsteps']
def jobs():
    tab=dict(f.jobs())
    for tag in ('b8-D','b8-S','b8-U','b8-L','b8-R','b8-off-w436-n960'):
        q=tab[tag] if tag in tab else dict(b.jobs())[tag]
        vs=NAMES[:];random.Random(tag+'clock').shuffle(vs)
        yield tag,dict(q,order=vs+vs[::-1],reps=11)
def render(q):
    if 'world'in q:
        sql=f.render(q)[0]
        assert sql.endswith(c.load_hook())
        load=sql[:-len(c.load_hook())];k=q['world']
        args={'Q':("'00000001',1",1 if k=='U'else f.p.RULES[k][1])}
    else:
        load=b.setup(q)
        args={'full':b.args(q)['full']}
    return load,*c.sql(q,args,actions=('native',),mem=(16384,),hook=False,reps=q['reps'])
def cases():
    for tag,x in t.cases('edge_time',jobs,render):
        rows=defaultdict(list)
        meta={}
        for part in x['parts']:
            v=part['v']
            for doc,label in zip(part['plans'],x['labels'],strict=True):
                r=c.read(doc)
                assert r['n']==label[-1] and doc['Planning Time']>=0 and doc['Execution Time']>0
                state=r['path'],r['b']
                assert meta.setdefault(v,state)==state
                rows[v].append((doc['Planning Time'],doc['Execution Time']))
        assert all(len(rows[v])==2*x['params']['reps'] for v in NAMES)
        yield tag,meta,rows
def report(xs):
    for tag,meta,rows in xs:
        print(tag,*( (v,*meta[v],round(median(p for p,e in rows[v]),3),round(median(e for p,e in rows[v]),3),
                  round(median(p+e for p,e in rows[v]),3))for v in NAMES))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
