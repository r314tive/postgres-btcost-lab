"""Frozen NDV contrast. Same heap, index and value ranks. Replace only
the pre-existing leading-column statistics with a complete ANALYZE sample."""
import random,sys,inspect
from collections import defaultdict,Counter
from statistics import median
if __package__:from . import tid_client as c,tid_ndv_cost as cost
else:import tid_client as c,tid_ndv_cost as cost
hp=c.hp
t=c.t
ARMS=cost.ARMS
NAMES=['bttidndv']
PHASES=('stale','fresh')
def jobs():
    for b,L in ((8,261),(32,1051)):
        for j,G in enumerate([2,11,38,78,129,L//4,L//2,L-2,L+2,3*L//2,2*L,4*L]):
            n=[22321,37779,48903,32813,40570,28323,41457,35129,47990,30360,41184,50210][j]
            K=round(n/G)
            w=[107,147,225,172,140,126,207,300,169,102,188,234][j]
            tag=f'ndv-b{b}-d{j}'
            ranks=[(G-1)*((5*i+3*j+2)%8)//7 for i in range(8)]
            sizes=[v+j*(3+i*i)for i,v in enumerate([22,68,124,202,313,487,845,1750])]
            q=dict(tag=tag,k=19,initial=76,n=G*K,width=w,block=b,layout='fan',
                   arms=hp.p.p.ARM,sizes=sizes,hook=hp.d.c.LIB,hook_build=hp.d.c.BUILD,
                   L=L,per=G,actual=K,ranks=ranks,offsets=[r*K for r in ranks],
                   panel='short' if j<5 else 'middle'if j<8 else 'long',group=j)
            assert K>8 and sum(sizes)+2000<q['n']
            yield tag,dict(hp.p.v.params(q,'ndv'),order=NAMES,runs=cost.RUNS,reps=5,client=c.u.pr.CLIENT[str(b)])
def render(q):
    env=dict(vars(c.m.pair),ARMS=ARMS)
    exec(inspect.getsource(c.m.pair.render).replace("'heap6'","'ndv7'"),env)
    setup,probe,labels=env['render'](q)
    assert 'LOAD' not in probe and 'lab.path' not in probe
    assert setup.count('hashint4(i+147)')==1
    setup=setup.replace('hashint4(i+147)','hashint4(i+1967)')
    # Timing, then a different backend for native EXPLAINs. Finally force
    # individual alternatives in a third backend to audit cost and timing.
    ctl,lb=hp.d.v.p.batch(q)
    lines=ctl.split('DEALLOCATE probe;')[0].splitlines()
    extra=[['off',a,k,i]for a,k,i in lb]
    for arm in ARMS[1:]:
        lines+=["SET LOCAL application_name='lab_"+arm+"';"]
        for i in (-1,0):
            for a in ('a','ba','i','bi'):
                lines+=['SET LOCAL lab.path=%d;'%hp.d.c.ACT.index(a)]
                for k in range(1,9):
                    lines+=[hp.d.c.pt.ld.EXPLAIN+'EXECUTE probe('+hp.d.v.p.s.bind(q,k)+');']
                    extra.append([arm,a,k,i])
    forced=hp.p.keys(q,'\n'.join(lines+['DEALLOCATE probe;','ROLLBACK;'])+'\n')
    all_labels=[]
    for phase in PHASES:
        all_labels+=[[phase,'client',*lb] for lb in labels]+[[phase,'forced',*lb]for lb in extra]
    return setup,probe+'--FORCED--\n'+forced+'--REFRESH--\nANALYZE t(tenant_id);\n',all_labels
def guest():
    src=inspect.getsource(t.guest)
    old='        raw=sql(probe)'
    assert src.count(old)==1
    src=src.replace(old,"""        exe=H/'reuse-pq'
        assert [hashlib.sha256(path.read_bytes()).hexdigest()for path in (exe,I/'lib/libpq.so')]==p['client']
        queries,refresh=probe.split('--REFRESH--')
        ordinary,control=queries.split('--FORCED--')
        wire,inspect=ordinary.split('--BOUNDARY--')
        assert 'LOAD' not in ordinary and 'lab.path' not in ordinary
        def run_phase():
            return run([exe],wire,timeout=125)+sql(inspect)+sql(control)
        raw=run_phase()
        sql(refresh)
        rec['updated']=json.loads(sql(STATS))
        assert json.loads(sql(PHYS))==rec['physical']
        raw+=run_phase()""")
    src=src.replace("assert json.loads(sql(STATS))==rec['stats']","assert json.loads(sql(STATS))==rec['updated']")
    env=dict(vars(t));exec(src,env)
    env['guest'](jobs,render)
def cases():
    for tag,x in t.cases('tid_ndv',jobs,render):
        q=x['params'];z=defaultdict(list);p={};raw={};f=defaultdict(list)
        a,b=[{r['attname']:r for r in x[k]} for k in ('stats','updated')]
        assert all(a[k]==b[k]for k in a if k!='tenant_id')
        assert a['tenant_id']['n_distinct']==-.25
        v=b['tenant_id']['n_distinct']
        assert (round(-q['n']*v) if v<0 else v)==q['actual']
        for (phase,kind,i,h,arm,k),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            if kind=='forced':
                mode,act,key,rep=i,h,arm,k
                u=hp.p.p.s.h.s.measure(doc,act,1)
                if rep>=0:f[phase,mode,act,key].append(u)
            elif h==2:
                u=hp.d.c.read(doc)
                assert u['n']==1
                if i>=0:p[phase,arm,k]=u
            elif k:
                assert doc['Plan']['n']==1 and doc['Plan']['ns']>0
                if i>=0:
                    val=doc['Plan']['ns']/1000
                    z[phase,arm,i,h].append(val);raw[phase,arm,i,h,k]=val
            else:assert doc['Plan']=={'C':8,'G':0}
        assert len(z)==2*len(ARMS)*2*q['runs'] and all(len(r)==8 for r in z.values())
        assert len(p)==2*8*len(ARMS) and len(raw)==8*len(z)
        assert len(f)==2*8*(8+4*(len(ARMS)-1))
        for (phase,arm,act,k),rr in f.items():
            assert len(rr)==(q['reps']if arm=='off'else 1)
            assert len({(u['path'],u['cost'],u['n'],u['b'])for u in rr})==1
            u=rr[0]
            assert u['b']==f['stale','off',u['path'],k][0]['b']
        for (phase,arm,k),u in p.items():
            ref=f[phase,arm if u['path'] in ('a','ba','i','bi') else 'off',u['path'],k][0]
            assert all(ref[j]==u[j] for j in ('path','cost','b'))
        yield tag,x,z,p,f,raw
def table(xs,phase):
    return {tag:{a:median((sum(z[phase,a,i,0])+sum(z[phase,a,i,1]))/2 for i in range(x['params']['runs'])) for a in ARMS}for tag,x,z,*_ in xs}
def report(xs):
    print(ARMS)
    for phase in PHASES:
        for panel in ('short','middle','long',8,32,None):
            rr=[r for r in xs if panel is None or panel in (r[1]['params']['panel'],r[1]['params']['block'])]
            if not rr:continue
            a=table(rr,phase)
            sums=[round(sum(t[k]for t in a.values()),2)for k in ARMS]
            changes=[sum(p[phase,v,k]['path']!=p[phase,'prior',k]['path']for t,x,z,p,*_ in rr for k in range(1,9))for v in ARMS]
            print(phase,panel,len(rr),sums,changes)
        for arm in ARMS[3:]:
            print(arm,c.u.compare(table(xs,phase),'prior',arm)[2:])
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
