"""Counterfactual path prices with the same planner, tables, arguments and snapshot."""
from pathlib import Path
from collections import Counter,defaultdict
from fractions import Fraction
import hashlib,sys,random
if __package__:
    from . import peek_gate as g
else:
    import peek_gate as g
pt,t=g.pt,g.t
LIB='8e0888cf65134dc9f778c0c9bf042dad9811954ff93ac9a53fa2961efda85e5e'
BUILD=hashlib.sha256(Path(__file__).with_name('bitmap_build.py').read_bytes()).hexdigest()
ACT=('native','a','i','ba','bi','ai','ia','seq','generic')
CTRL=ACT[1:8]
MEM=(16384,64)
DESIGN=('b32-w700-k110-n4000-middle','b8-w320-k1-n18000','b8-w280-k45-n4500-fresh',
        'b8-w320-k4-n4500-fresh','b8-w280-k45-n18000','b32-w968-k1-n18000',
        'b8-w1000-k225-n4500','b8-w1000-k225-n18000','b32-w950-k500-n6800',
        'b8-w1060-k125-n9200-fresh','b8-w1000-k225-n4500-two','b8-w280-k45-n4500-avoid')
def params(p):
    return dict(p,order=['base'],hook=LIB,hook_build=BUILD)
def jobs():
    tab=dict(g.jobs())
    for tag in DESIGN:yield tag,params(tab[tag])
def load_hook():
    return rf"""
SELECT 1 / ((encode(sha256(pg_read_binary_file(setting || '/bt_bitmap.so')),'hex')='{LIB}')::int) AS verified FROM pg_config WHERE name='PKGLIBDIR' \gset
"""
def keys(p):
    return {k:(args,int(k in 'XYR'))for k,args in pt.keys(p).items()}
def sql(p,args,actions=ACT,mem=MEM,hook=True,reps=2):
    lines=(["LOAD '$libdir/bt_bitmap';"] if hook else [])+['SET max_parallel_workers_per_gather=0;','BEGIN ISOLATION LEVEL REPEATABLE READ;']
    labels=[]
    for limit in mem:
        lines+=[f"SET LOCAL work_mem='{limit}kB';"]
        arms=list(actions);random.Random(str(limit)+p['tag']).shuffle(arms)
        for arm in arms:
            if hook:lines+=['SET LOCAL lab.path='+str(ACT.index(arm) if arm in CTRL else 0)+';']
            lines+=['SET LOCAL plan_cache_mode=force_'+('generic'if arm=='generic'else 'custom')+'_plan;',
                    'PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;']
            for k,(cmd,rows) in args.items():
                call=pt.ld.EXPLAIN+'EXECUTE probe('+cmd+')'
                lines.append(call+r' \g /dev/null')
                for i in range(reps):
                    lines.append(call+';')
                    labels.append([limit,arm,k,i,rows])
            lines+=['DEALLOCATE probe;']
    lines+=['ROLLBACK;']
    return '\n'.join(lines)+'\n',labels
def render(p):return g.render(p)[0]+load_hook(),*sql(p,keys(p))
def B(plan):return t.metric({'Plan':plan})[1]
def read(d):
    r=pt.ld.read_plan(d);root=d['Plan']; ns=list(t.nodes(root))
    kind=root['Node Type']
    idx=[n for n in ns if n['Node Type']=='Bitmap Index Scan']
    path=r['path'].replace('t_by_id','i').replace('t_a','a').replace(',','')
    if kind=='Bitmap Heap Scan':
        path=('b' if len(idx)==1 else '')+path
        assert path in ('ba','bi','ai','ia')
        assert len(idx)==1 or ns[1]['Node Type']=='BitmapAnd'
    elif kind=='Index Scan':assert path in ('a','i')
    else:assert kind=='Seq Scan' and path=='seq',(kind,path)
    r.update(path=path,exact=root.get('Exact Heap Blocks',0),lossy=root.get('Lossy Heap Blocks',0),
             recheck=root.get('Rows Removed by Index Recheck',0),filtered=root.get('Rows Removed by Filter',0),
             ix=[(B(n),n['Actual Rows'],n['Actual Loops'],n.get('Index Searches',0))for n in idx])
    if idx:
        r['heap']=r['b']-sum(j[0]for j in r['ix'])
        assert B(ns[1])==sum(j[0]for j in r['ix'])
    return r
def summary(x):
    obs={}
    for part in x['parts']:
        for (limit,arm,k,i,rows),d in zip(x['labels'],part['plans'],strict=True):
            r=read(d);v=part['v']
            assert r['n']==rows and (arm not in CTRL or r['path']==arm),(v,arm,r)
            key=v,limit,k,arm
            if i:
                old=obs[key]
                assert all(old[f]==r[f]for f in ('path','b','cost','ix','exact','lossy','recheck','filtered')),(x['params']['tag'],key,old,r)
            obs[key]=r
    return obs
def cases():
    for tag,x in t.cases('bitmap_control',jobs,render):
        yield tag,x,summary(x)
def points(xs):
    for tag,x,z in xs:
        for v,m,k in sorted({i[:3]for i in z}):
            yield tag,v,m,k,{arm:z[v,m,k,arm]for arm in ACT}
def audit(xs):
    vals=defaultdict(list);errors=Counter();early=Counter()
    for tag,v,m,k,d in points(xs):
        prices={a:r['b']for a,r in d.items()}
        best=min(prices[a]for a in CTRL)
        arm=min(CTRL,key=prices.get)
        vals[m].append((tag,k,arm,best,prices,d))
        for a in ('ba','bi','ai','ia'):
            r=d[a]
            errors[a,r['heap']-r['exact']-r['lossy']]+=1
            if r['ix'][-1][2]==0:early[a]+=1
    print('heap surplus',errors,'short circuit',early)
    for m,rs in vals.items():
        print('limit',m,'n',len(rs),'wins',Counter(r[2]for r in rs),'best',sum(r[3]for r in rs))
        for a in ACT:print(a,sum(r[4][a]for r in rs),max((Fraction(p[a],b),tag,k,p[a],b)for tag,k,_,b,p,d in rs))
        print('order gap',max((abs(p['ai']-p['ia']),tag,k,p['ai'],p['ia'])for tag,k,_,b,p,d in rs))
        print('AND gain',max((Fraction(min(p['a'],p['i']),min(p['ai'],p['ia'])),tag,k,p)for tag,k,_,b,p,d in rs))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit(list(cases()))
