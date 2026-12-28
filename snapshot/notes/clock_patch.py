"""Mirrored backend order with forced paths and physical invariant checks."""
import random,sys
from collections import Counter,defaultdict
from statistics import median
if __package__:
    from . import clock_train as s
else:
    import clock_train as s
c,t=s.c,s.t
NAMES=['base','btpack','btbatch']
def jobs():
    for tag,q in s.jobs():
        g=q['suite']
        if g=='twin'and q['world']not in 'DSU':continue
        if g=='packed'and q['n']!=960:continue
        if g=='switch'and q['width']not in (96,396,204,342):continue
        if g=='reversal'and q['width'] not in (144,444):continue
        vs=NAMES[:];random.Random('ab'+tag).shuffle(vs)
        yield tag,dict(q,order=vs+vs[::-1],reps=5)
def render(q):
    load,args=s.workload(q)
    if q['suite']=='switch':args={k:args[k]for k in ('edge','zero','spread')}
    if q['suite']=='reversal':args={k:args[k]for k in ('zero','hidden','i_hot')}
    if q['suite']=='packed':args={'full':args['full']}
    rng=random.Random(q['tag']+'pack')
    labels=[];lines=s.begin()
    seq=[(m,k)for m in c.MEM for k in args]
    for i in range(-1,q['reps']):
        rng.shuffle(seq)
        for m,k in seq:
            cmd,rows=args[k]
            order=s.ARMS[:];rng.shuffle(order)
            for j,arm in enumerate(order):
                lines+=s.statement(m,arm,cmd)
                labels.append([m,k,arm,i,j,rows])
    lines+=['DEALLOCATE probe;','ROLLBACK;']
    return load+c.load_hook(),'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in t.cases('clock_patch',jobs,render):
        obs=defaultdict(list);sign={}
        for p,part in enumerate(x['parts']):
            for label,doc in zip(x['labels'],part['plans'],strict=True):
                m,k,a,i,j,n=label
                q=s.measure(doc,a,n)
                key=m,k,a
                same=tuple(q[f]for f in ('path','b','plan_b','n','cost','ix','exact','lossy','recheck','filtered','search','index_rows'))
                if i<0:continue
                assert same==sign.setdefault(key,same),(tag,p,a,k,i,sign[key],same)
                q['boot']=int(p>=len(NAMES))
                obs[m,k,a,part['v']].append(q)
        yield tag,x,obs
def pairs(xs):
    for tag,x,z in xs:
        for m,k,a in sorted({i[:3]for i in z}):
            rows={v:z[m,k,a,v]for v in NAMES}
            assert all(len(q)==10 for q in rows.values())
            yield tag,x,m,k,a,rows
def report(xs):
    items=list(pairs(xs))
    for label,arms in [('bitmaps',['ba','bi','ai','ia']),('controls',['a','i','seq']),('native',['native'])]:
        ys=[(tag,x,m,k,a,rows)for tag,x,m,k,a,rows in items if a in arms]
        vals=[[median(q['us']for q in row[v])for v in NAMES]for *_,row in ys]
        print(label,len(ys),[round(sum(col),1)for col in zip(*vals)],'cold',sum(q['reads']>0 for *_,row in ys for col in row.values()for q in col))
        for j in (1,2):
            ratios=[a[j]/a[0]for a in vals]
            print(NAMES[j],round(median(ratios),4),sum(v<1 for v in ratios),sum(v>1 for v in ratios),
                  sum(v>1.10 for v in ratios),round(max(ratios),3))
    for tag,x,m,k,a,rows in items:
        if tag in ('b8-D','b8-S','b8-U') and m==16384 and a in ('a','ai','ia'):
            print(tag,m,a,[(v,median(q['us']for q in rows[v]))for v in NAMES])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
