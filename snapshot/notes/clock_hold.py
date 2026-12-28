"""Primary contrast: sum of per-case median (Planning + Execution) time of
transfer vs native, base binary, warm, equal weight for each query x work_mem.
Additional comparators: small, plan. Secondary experiment: fixed weights on btbatch.
"""
from collections import defaultdict
import random,sys
if __package__:
    from . import clock_train as s,clock_data as d
else:
    import clock_train as s,clock_data as d
PLUGIN={
  "source": "f035432356c4e31a1ee225e7ef647f0193ed62424bcd2b7bddd3575d49c50e6a",
  "8": "548c227bbe1709a5b6e635e6316a466362310f162171bdd532b5fd0c3d062687",
  "32": "548c227bbe1709a5b6e635e6316a466362310f162171bdd532b5fd0c3d062687"
}
NAMES=['base','btbatch']
ROLES=['small','transfer','plan']
ARMS=s.ARMS+ROLES
def jobs():
    for tag,q in d.jobs():
        vs=NAMES[:];random.Random(tag).shuffle(vs)
        yield tag,dict(q,suite='hold',order=vs,reps=len(ARMS),hook=PLUGIN[str(q['block'])])
def render(q):
    rng=random.Random(q['tag']+'hold')
    args=d.keys(q)
    lines=s.begin()
    lines[0]=lines[0].replace('bt_bitmap','bt_clock')
    labels=[];seq=[(m,k)for m in s.c.MEM for k in args]
    width=len(ARMS);schedule={}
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
                lines+=[f"SET LOCAL work_mem='{m}kB';",f"SET LOCAL lab.path={ARMS.index(arm)};",
                        s.c.pt.ld.EXPLAIN+'EXECUTE probe('+cmd+');']
                labels.append([m,k,arm,i,j,rows])
    lines+=['DEALLOCATE probe;','ROLLBACK;']
    load=d.fixture(q)+s.c.load_hook().replace('bt_bitmap','bt_clock').replace(s.c.LIB,q['hook'])
    return load,'\n'.join(lines)+'\n',labels
def summary(x,part):
    obs=defaultdict(list)
    for (m,k,a,i,j,n),doc in zip(x['labels'],part['plans'],strict=True):
        u=s.measure(doc,'native' if a in ROLES else a,n)
        if i<0:continue
        u['pos']=j;u['rep']=i
        obs[m,k,a].append(u)
    for (m,k,a),items in obs.items():
        assert sorted(u['pos']for u in items)==list(range(len(ARMS)))
        for u in items:
            assert all(u[f]==items[0][f]for f in ('path','b','n','ix','exact','lossy','recheck','filtered','cost'))
            assert u['b']==obs[m,k,u['path']][0]['b']
    return obs
def cases():
    for tag,x in s.t.cases('clock_hold',jobs,render):
        yield tag,x,{p['v']:summary(x,p)for p in x['parts']}
if __name__=='__main__':
    if '--guest'in sys.argv:s.t.guest(jobs,render)
    else:
        for tag,x,z in cases():print(tag,len(z))
