"""First versus subsequent plans after a private postmaster restart. RAM-backed data directory."""
import sys,random,inspect
from collections import Counter,defaultdict
from statistics import median
if __package__:
    from . import clock_train as s
else:
    import clock_train as s
t,c=s.t,s.c
NAMES=['base']
SEP='\n-- fresh private postmaster --\n'
PICKS=[('b8-S','Q'),('b8-D','Q'),('b8-U','Q'),('b8-off-w436-n960','full'),
       ('b8-w180-k31-n12888-neutral-join_end','zero'),
       ('b32-w444-k37-n10667-fresh-i_head','zero'),
       ('b8-w396-k1-n16880-reverse-join_end','edge'),
       ('b32-w342-k257-n17340-neutral-join_end','spread')]
def jobs():
    tab=dict(s.jobs())
    for tag,k in PICKS:yield tag,dict(tab[tag],reps=3,arg=k)
def render(q):
    load,args=s.workload(q)
    k=q['arg'];cmd,n=args[k]
    labels=[];scripts=[]
    rng=random.Random('cold'+q['tag'])
    for i in range(q['reps']):
        seq=list(c.CTRL);rng.shuffle(seq)
        for j,a in enumerate(seq):
            lines=s.begin()
            for step in range(4):
                lines+=s.statement(16384,a,cmd)
                labels.append([k,a,i,j,step,n])
            lines+=['DEALLOCATE probe;','ROLLBACK;']
            scripts.append('\n'.join(lines)+'\n')
    return load+c.load_hook(),SEP.join(scripts),labels
def guest():
    src=inspect.getsource(t.guest)
    before='        raw=sql(probe)'
    assert src.count(before)==1
    src=src.replace(before,"""        chunks=[]
        for i,job in enumerate(probe.split("""+repr(SEP)+""")):
            if time.time()>DEAD-240:raise RuntimeError('deadline')
            if i:start(v)
            chunks.append(sql(job))
        raw=''.join(chunks)""")
    env=dict(vars(t));exec(src,env)
    env['guest'](jobs,render)
def cases():
    for tag,x in t.cases('clock_cold',jobs,render):
        z=defaultdict(list)
        for (k,a,i,j,step,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            r=s.measure(doc,a,n)
            assert r['reads']>0 if step==0 else r['reads']==0,(tag,a,step,r)
            if step:
                # The first executor initialization also touches catalog buffers.
                first=z[a,0][-1]
                assert all(r[j]==first[j] for j in ('path','n','exact','lossy','filtered','recheck','search'))
                assert r['b']<=first['b']
                assert step==1 or r['b']==z[a,1][-1]['b']
            z[a,step].append(r)
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        def collect(a):
            first=z[a,0];warm=z[a,1]+z[a,2]+z[a,3]
            return first[0]['b'],first[0]['reads'],median(r['us']for r in first),median(r['us']for r in warm),warm[0]['b']
        vals={a:collect(a)for a in c.CTRL}
        print(tag,min(vals,key=lambda a:vals[a][2]),min(vals,key=lambda a:vals[a][3]),vals['a'],vals['ai'],vals['i'])
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
