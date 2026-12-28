"""Randomized, position-balanced custom plans. One shared table, base only."""
from collections import Counter,defaultdict
from statistics import median
import random,sys
if __package__:
    from . import edge_fence as f,edge_truth as b,edge_data as d,run_data as r,run_limits as lim
else:
    import edge_fence as f,edge_truth as b,edge_data as d,run_data as r,run_limits as lim
c,t=f.c,f.t
NAMES=['base']
ARMS=['native',*c.CTRL]
def design():
    for tag,q in f.jobs():
        if q['world'] in 'DSULR':yield tag,dict(q,suite='twin')
    for tag,q in b.jobs():
        if q['n'] in (960,5200):yield tag,q
    for tag,q in d.jobs():
        if q['layout']=='join_end':yield tag,dict(q,suite='switch')
    for tag,q in r.jobs():
        if q['layout']=='i_head' and not q['stale']:yield tag,dict(q,suite='reversal')
    for tag,q in lim.jobs():
        if q['suite']=='mix':yield tag,dict(q,suite='frequent')
def jobs():
    for tag,q in design():
        yield tag,dict(c.params(q),reps=8)
def workload(q):
    suite=q['suite']
    if suite=='twin':
        sql=f.render(q)[0]
        assert sql.endswith(c.load_hook())
        k=q['world']
        return sql[:-len(c.load_hook())],{'Q':("'00000001',1",1 if k=='U'else f.p.RULES[k][1])}
    if suite=='packed':return b.setup(q),b.args(q)
    if suite=='switch':return d.fixture(q),d.keys(q)
    if suite=='reversal':return r.fixture(q),r.keys(q)
    if suite=='frequent':return lim.setup(dict(q,suite='mix')),{'both':("'x',42",60000),'rare':("'y',43",5000)}
    raise ValueError(q)
def begin():
    return ["LOAD '$libdir/bt_bitmap';","SET max_parallel_workers_per_gather=0;",
            "BEGIN ISOLATION LEVEL REPEATABLE READ;","SET LOCAL plan_cache_mode=force_custom_plan;",
            "PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;"]
def statement(m,arm,cmd):
    return [f"SET LOCAL work_mem='{m}kB';",f"SET LOCAL lab.path={c.ACT.index(arm)};",
            c.pt.ld.EXPLAIN+'EXECUTE probe('+cmd+');']
def batch(q,load,args):
    rng=random.Random(q['tag']+'latency')
    labels=[];lines=begin()
    seq=[(m,k)for m in c.MEM for k in args]
    width=len(ARMS)
    schedule={}
    assert q['reps']==width
    for m,k in seq:
        first=ARMS[:];rng.shuffle(first)
        offsets=list(range(width));rng.shuffle(offsets)
        schedule[m,k]=[first[r:]+first[:r]for r in offsets]
    for i in range(-1,width):
        rng.shuffle(seq)
        for m,k in seq:
            cmd,rows=args[k]
            if i<0:
                order=ARMS[:];rng.shuffle(order)
            else:order=schedule[m,k][i]
            for j,arm in enumerate(order):
                lines+=statement(m,arm,cmd)
                labels.append([m,k,arm,i,j,rows])
    lines+=['DEALLOCATE probe;','ROLLBACK;']
    return load+c.load_hook(),'\n'.join(lines)+'\n',labels
def render(q):return batch(q,*workload(q))
def measure(doc,arm,n):
    r=c.read(doc)
    assert r['n']==n and (arm=='native' or arm==r['path'])
    plan=doc['Plan']
    ns=list(t.nodes(plan))
    assert doc['Planning Time']>=0 and doc['Execution Time']>0
    return dict(r,us=1000*doc['Execution Time'],prep=1000*doc['Planning Time'],
                reads=plan['Shared Read Blocks'],search=sum(x.get('Index Searches',0)for x in ns),
                est=plan['Plan Rows'],index_rows=[(x['Index Name'],x['Actual Rows'],c.B(x))for x in ns if x['Node Type']=='Bitmap Index Scan'])
def summary(x):
    obs=defaultdict(list);cold=Counter()
    for part in x['parts']:
        for (m,k,arm,i,j,n),doc in zip(x['labels'],part['plans'],strict=True):
            r=measure(doc,arm,n)
            if i<0:continue
            if r['reads']:cold['cold']+=1
            r['pos']=j;r['rep']=i
            obs[m,k,arm].append(r)
    for (m,k,a),items in obs.items():
        assert sorted(u['pos']for u in items)==list(range(8))
        for u in items:
            assert all(u[f]==items[0][f]for f in ('path','b','n','ix','exact','lossy','recheck','filtered','cost'))
        assert items[0]['b']==obs[m,k,items[0]['path']][0]['b']
    return obs
def cases():
    for tag,x in t.cases('clock_train',jobs,render):
        yield tag,x,summary(x)
def points(xs):
    for tag,x,z in xs:
        for m,k in sorted({i[:2]for i in z}):
            yield tag,x,m,k,{a:z[m,k,a]for a in ARMS}
def report(xs):
    count=Counter();winners=Counter();cold=Counter()
    for tag,x,m,k,z in points(xs):
        prices={a:median(q['us']for q in z[a])for a in c.CTRL}
        win=min(prices,key=prices.get)
        base=z['native'][0]['path']
        winners[win]+=1
        count['points']+=1
        count['measured']+=sum(len(reps)for reps in z.values())
        count['reads']+=sum(r['reads']>0 for reps in z.values() for r in reps)
        if x['params']['suite']=='twin'and m==16384:
            print(tag,base,win,[(a,round(v,1))for a,v in prices.items()])
    print(count,winners)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
