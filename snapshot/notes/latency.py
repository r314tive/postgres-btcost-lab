"""Paired order-balanced re-planning. Timed metric is EXPLAIN Planning Time."""
import sys,statistics,random
from collections import defaultdict
if __package__:
    from . import triallab as t,freshkeys as f
else:
    import triallab as t,freshkeys as f
NAMES=['base','plainmix','mixfast','project']
def jobs():
    for case in ('s03','s09'):
        tag,b,p=next(q for q in f.jobs() if q[0].startswith(case) and q[0].endswith('skew-g'))
        rnd=random.Random('plan-time-'+tag)
        order=NAMES.copy()
        rnd.shuffle(order)
        rounds=[order[i:]+order[:i] for i in range(len(order))]
        schedule=rounds+[r[::-1] for r in reversed(rounds)]
        yield tag,dict(tag=tag,block=b,setting=p,warm=12,reps=96,order=sum(schedule,[]))
def render(p):
    cfg=p['setting']
    load,_=f.render(cfg)
    lines=[f"SET random_page_cost = {cfg['rpc']};",
           r"SELECT a FROM t WHERE id=1 \gset key_"]
    shapes={'prefix':('text,bigint','a=$1 AND id=$2',":'key_a',1"),
            'point':('text','a=$1',":'key_a'"),
            'number':('bigint','id=$1','1')}
    schedule=[(m,k) for m in ('generic','custom') for k in shapes]
    labels=[]
    shuffle=random.Random('plans-'+p['tag'])
    for i in range(p['warm']+p['reps']):
        shuffle.shuffle(schedule)
        for mode,kind in schedule:
            sig,clauses,args=shapes[kind]
            lines.extend([f"SET plan_cache_mode = force_{mode}_plan;",
                          f"PREPARE tm({sig}) AS SELECT id FROM t WHERE {clauses};",
                          f"EXPLAIN (BUFFERS OFF, SUMMARY ON, FORMAT JSON) EXECUTE tm({args});",
                          "DEALLOCATE tm;"])
            labels.append([i,mode,kind])
    return load,'\n'.join(lines)+'\n',labels
def cases():yield from t.cases('latency',jobs,render)
def audit():
    for tag,x in cases():
        p=x['params']
        data=defaultdict(lambda:defaultdict(list))
        paths=defaultdict(set)
        for part in x['parts']:
            v=part['v']
            group=defaultdict(list)
            for (i,mode,k),doc in zip(x['labels'],part['plans']):
                assert 'Actual Rows' not in doc['Plan']
                if i<p['warm']:continue
                label=mode+'-'+k
                group[label].append(round(doc['Planning Time']*1000))
                paths[(label,v)].add((t.metric(doc)[0],doc['Plan']['Total Cost']))
            for label,draw in group.items():
                assert len(draw)==p['reps']
                data[label][v].append(statistics.median(draw))
        assert all(len(y)==1 for y in paths.values())
        for label,bench in sorted(data.items()):
            assert all(len(bench[v])==8 for v in NAMES)
            for v in NAMES:
                delta=[a-b for a,b in zip(bench[v],bench['base'])]
                print(tag,label,v,'us',statistics.median(bench[v]),'paired',statistics.median(delta),'range',min(delta),max(delta),'path',next(iter(paths[label,v])))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
