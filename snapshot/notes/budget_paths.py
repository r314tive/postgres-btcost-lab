"""Fixed comparison. Hold lecture examples separate from ten new fixtures.
Trace every EXPLAIN and query-type counter, then time with mirror order.
"""
import sys,random
from collections import defaultdict,Counter
if __package__:from . import budget_trace as b,budget_sql as sql,budget_fresh as fresh
else:import budget_trace as b,budget_sql as sql,budget_fresh as fresh
t=b.t
old=b.old
NAMES=old.NAMES
ARMS=dict(old.s.QUERIES,
          closed=sql.query(2).replace('   ORDER BY a\n',''),
          q2=sql.query(2),q8=sql.query(8),q32=sql.query(32),q128=sql.query(128))
MODES=('custom','generic','auto')
def sample(wire=False):
    for series in (old,fresh):
        for tag,q in series.jobs():
            vs=NAMES.copy();random.Random(tag+'budget-order').shuffle(vs)
            yield tag,dict(q,order=(vs+vs[::-1] if wire else vs),client=old.w.CLIENT[q['block']],runs=4 if wire else 1)
def jobs():yield from sample()
def params(q):
    if q['plate']=='alias':
        seq=old.w.args(q);choices=[]
        for i in range(5):
            if i%2==0:seq.reverse()
            choices.extend(seq)
        return old.render(dict(q,runs=5))[0],choices
    specs=fresh.args(q)
    return fresh.load(q),specs+specs[2:]+specs[:2]
def batch(q):
    load,keys=params(q)
    cmd=['SET random_page_cost=4;'];labels=[]
    rng=random.Random(q['tag']+'budget')
    for mode in MODES:
        setting='auto' if mode=='auto' else f'force_{mode}_plan'
        cmd.append('SET plan_cache_mode='+setting+';')
        variants=list(ARMS)
        for rep in range(-1,q['runs']):
            rng.shuffle(variants)
            for k in variants:
                cmd.append('!'+' '.join(ARMS[k].split()))
                for kind,key,ident,n in keys:
                    cmd.append(f'?{key}|{ident}|{n}');labels.append([mode,k,rep,kind,n])
                cmd+=['#','DEALLOCATE probe;'];labels.append([mode,k,rep,'check',len(keys)])
    return load,'\n'.join(cmd)+'\n',labels
def render(q):
    setup,raw,labels=batch(q)
    return setup,*b.translate(raw,labels)
def cases():yield from b.cases('budget_paths',jobs,render)
def report(xs):
    for v in NAMES:
        for mode in MODES:
            print(v,mode, [(k,int(sum(r['b']for _,_,d in xs for r in d[v,mode,k,0])))for k in ARMS])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
