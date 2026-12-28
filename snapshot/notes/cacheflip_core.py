"""Same multiset and identical suffix, two extreme prefixes. Warm libpq
sessions with unforced timing. A second connection traces automatic plans,
a third times every alternative. Disjoint observations, no shared PREPARE."""
import sys,random,inspect,math
from statistics import median
from collections import Counter,defaultdict
if __package__:from . import tid_only as s
else:import tid_only as s
t=s.t
hp=s.hp
NAMES=['base','btedgeonly','btmatch','btvisits']
MODES=['force_custom_plan','auto','force_generic_plan']
PFX=('low','high')
TAIL={'cheap':[1,1,1,2,2,1,3,4], 'even':[1,2,3,4,5,6,7,8], 'rich':[5,6,7,8,8,8,7,8]}
CELLS=[(a,b)for a in TAIL for b in PFX]
QUERY="SELECT id FROM t WHERE a=$1 AND id=$2"
META="""SELECT json_build_array(json_build_object('Plan',json_build_object(
'C',custom_plans,'G',generic_plans))) FROM pg_prepared_statements WHERE name='probe';"""
def sample(q,versions=NAMES):
    order=versions.copy();random.Random(q['group']+'flip-boot').shuffle(order)
    if q['extra']:order.reverse()
    return dict(q,order=order+order[::-1],runs=3,reps=2,client=s.u.pr.CLIENT[str(q['block'])])
def seq(q,tail,lead):
    head=([1]*5+[8]*5)[::(1 if lead=='low'else -1)]
    rng=random.Random(q['group']+'flow'+tail)
    for _ in range(4):
        keys=list(TAIL[tail]);rng.shuffle(keys);head.extend(keys)
    return head
def generic_sql(q):
    # A cached generic statement ignores subsequent changes to lab.path.
    # Each control needs its own PREPARE and warmup.
    sql=[];lb=[]
    for arm in ['native','a','i','ba','bi']:
        part,keys=hp.d.v.p.batch(dict(q,arms=[arm],reps=1))
        sql.append(part.replace('force_custom_plan','force_generic_plan'))
        lb.extend([['generic',*r]for r in keys])
    return '\n'.join(sql),lb
def render(q,setup,clean=False):
    rng=random.Random(q['group']+'flip-wire')
    labels=[]
    header=['SET max_parallel_workers_per_gather=0;','BEGIN ISOLATION LEVEL REPEATABLE READ;',
            "SET LOCAL work_mem='16384kB';"]
    lines=header.copy()
    for i in range(-1,q['runs']):
        order=[(a,b,m)for a,b in CELLS for m in MODES]
        rng.shuffle(order)
        if i<0:order=[('even','low',MODES[0]),('even','high',MODES[2])]
        for a,b,mode in order:
            lines+=['SET LOCAL plan_cache_mode='+mode+';','!'+QUERY]
            keys=seq(q,a,b) if i>=0 else list(range(1,9))
            for pos,k in enumerate(keys,1):
                value=hp.p.ID+43*(q['offsets'][k-1]+k)
                lines+=['?'+f's{k:07d}'.ljust(q['width'],'x')+'|'+str(value)+'|1']
                labels.append(['wire',i,a,b,mode,pos,k])
            lines+=['#','DEALLOCATE probe;']
            labels.append(['wire',i,a,b,mode,0,0])
    lines+=['ROLLBACK;','--BOUNDARY--']+header+['SET LOCAL plan_cache_mode=auto;']
    for a,b in CELLS:
        lines+=['PREPARE probe(text,bigint) AS '+QUERY+';']
        for pos,k in enumerate(seq(q,a,b),1):
            lines+=[hp.d.c.pt.ld.EXPLAIN+'EXECUTE probe('+hp.d.v.p.s.bind(q,k)+');',META]
            labels.extend([['trace',pos,a,b,k],['counter',pos,a,b,k]])
        lines+=['DEALLOCATE probe;']
    lines+=['ROLLBACK;','--FORCED--']
    for mode in ('custom','generic'):
        if clean and mode=='generic':
            sql,lb=generic_sql(q)
            lines.append(sql);labels.extend(lb)
            continue
        params=q if mode=='custom'else dict(q,arms=['native','a','i','ba','bi'],reps=1)
        sql,lb=hp.d.v.p.batch(params)
        if mode=='generic':sql=sql.replace('force_custom_plan','force_generic_plan')
        lines+=[sql]
        labels.extend([[mode,*r]for r in lb])
    return setup,hp.p.keys(q,'\n'.join(lines)+'\n'),labels
def run(jobs,render):
    env=dict(vars(s.e),jobs=jobs,render=render)
    exec(inspect.getsource(s.e.guest),env)
    env['guest']()
def plan(p):return (p['path'],p['cost'],p['b'])
def cases(script,jobs,render,reference=None,versions=NAMES):
    NAMES=versions
    for tag,x in t.cases(script,jobs,render):
        q=x['params'];z=defaultdict(list);f=defaultdict(list);trace={};cnt={};obs={}
        assert x['aux']['actual']==q['actual'] and x['aux_query']==s.e.AUX
        assert q['order']==q['order'][::-1] and sorted(q['order'][:len(NAMES)])==sorted(NAMES)
        assert 'LOAD' not in x['probe'].split('--FORCED--')[0] and 'lab.path' not in x['probe'].split('--FORCED--')[0]
        for j,part in enumerate(x['parts']):
            v=part['v'];r=int(j>=len(NAMES))
            first_generic=None
            for (kind,*args),doc in zip(x['labels'],part['plans'],strict=True):
                if kind=='wire':
                    i,a,b,mode,pos,k=args
                    u=doc['Plan']
                    if k:
                        assert u['n']==1 and u['ns']>0
                        if i>=0:
                            assert len(z[v,a,b,mode,r,i])==pos-1
                            z[v,a,b,mode,r,i].append(u['ns']/1000)
                    else:
                        assert u['C']+u['G']==(8 if i<0 else 42)
                        if mode==MODES[0]:assert u['G']==0
                        if mode==MODES[2]:assert u['C']==0
                        if mode=='auto'and i>=0:
                            assert u['C']>=5 and cnt.setdefault((v,a,b),u['C'])==u['C']
                elif kind in ('trace','counter'):
                    pos,a,b,k=args
                    key=(v,a,b,pos)
                    if kind=='counter':
                        u=doc['Plan']
                        assert u['C']+u['G']==pos and obs.setdefault(key,u['C'])==u['C']
                    else:
                        u=hp.d.c.read(doc)
                        assert u['n']==1 and plan(trace.setdefault(key,u))==plan(u)
                else:
                    act,k,rep=args
                    if kind=='generic' and reference is not None:
                        # Old diagnostic session reused the first forced path.
                        # Keep it as a negative control and exclude all of it.
                        u=hp.d.c.read(doc)
                        if first_generic is None:first_generic=u['path']
                        assert u['path']==first_generic and u['n']==1
                        continue
                    u=hp.p.p.s.h.s.measure(doc,act,1)
                    if rep>=0:f[v,kind,act,k].append(u)
        if reference is not None:
            orig,controls=reference[tag]
            assert orig['stats']==x['stats'] and orig['setup']==x['setup'] and orig['aux']==x['aux']
            assert orig['bins']==x['bins']
            f.update(controls)
        assert len(z)==len(NAMES)*len(CELLS)*3*2*q['runs'] and all(len(r)==42 for r in z.values())
        assert len(f)==len(NAMES)*(len(q['arms'])+5)*8
        assert len(cnt)==len(NAMES)*len(CELLS) and len(obs)==len(trace)==42*len(cnt)
        for (v,kind,act,k),rr in f.items():
            assert len(rr)==((1 if reference is not None else 2)if kind=='generic'else q['reps']*2)
            assert len({plan(u)for u in rr})==1
            u=rr[0]
            assert u['b']==f['base','custom',u['path'],k][0]['b']
            if act in ('a','ba')or (v=='btedgeonly'and kind=='generic'):
                assert plan(u)==plan(f['base',kind,act,k][0])
            if kind=='custom'and v=='btmatch':assert plan(u)==plan(f['btedgeonly',kind,act,k][0])
        for (v,a,b),num in cnt.items():
            used=0
            for pos,k in enumerate(seq(q,a,b),1):
                key=v,a,b,pos
                if v not in ('btvalue','btvisitvalue'):
                    assert obs[key]==min(pos,num)
                assert obs[key]-used in (0,1)
                mode='custom' if obs[key]>used else 'generic'
                used=obs[key]
                trace[key]['mode']=mode
                # The first use of a path in the trace session may charge
                # extra buffers. Compare prices and actions, preserve B.
                u,ref=trace[key],f[v,mode,'native',k][0]
                assert plan(u)[:2]==plan(ref)[:2],(tag,key,plan(u),plan(ref))
            assert used==num
        yield tag,x,z,cnt,f,trace
def duration(row,v,a,b,mode,start=0,stop=42):
    _,x,z,*_=row
    return median(sum(z[v,a,b,mode,r,i][start:stop])for r in range(2) for i in range(x['params']['runs']))
def report(xs):
    print(NAMES)
    for v in NAMES:
        print(v,Counter(u for t,x,z,cnt,*_ in xs for (w,a,b),u in cnt.items()if w==v))
        for mode in MODES:
            print(mode, [round(sum(duration(row,v,a,b,mode) for row in xs),1)for a,b in CELLS])
        ratios=[]
        for row in xs:
            for a in TAIL:
                lo,hi=[duration(row,v,a,b,'auto',10)for b in PFX]
                if row[3][v,a,'low']!=row[3][v,a,'high']:ratios.append((max(lo/hi,hi/lo),row[0],a,lo,hi,row[3][v,a,'low'],row[3][v,a,'high']))
        print('history',len(ratios),max(ratios,default=None))
    for t,x,z,cnt,f,trace in xs:
        print(t,[f[v,'generic','native',1][0]['cost'] for v in NAMES],[[cnt[v,a,b]for a,b in CELLS]for v in NAMES])
