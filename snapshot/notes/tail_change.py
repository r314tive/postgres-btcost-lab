"""All treatments have live named plans on the same connection. Observe before append,
after append and after ANALYZE. End with rollback of DML and ANALYZE."""
import inspect,sys,random
from collections import defaultdict
from statistics import median
if __package__:from . import tail_stress as v
else:import tail_stress as v
r=v.r
s=v.s
h=v.h
t=v.t
NAMES=v.NAMES
WATCH={'source':'54806dfa964343bb1c0c6d82b678be5b5b698931d8da68c99aeb031e4802e4bc',
       '8':'fa3fc7cc4a3bb496c8643d50627b54d2ec9913ade7eaff99c70c2aa7759f04e6',
       '32':'fa3fc7cc4a3bb496c8643d50627b54d2ec9913ade7eaff99c70c2aa7759f04e6'}
ARMS=['auto','a','i','packed','keep']
MODE=dict(r.ROUTE,auto=0)
STREAM='XYTFGJWUECH'
def jobs():
    for tag,q in v.jobs():
        yield tag,dict(q,suite='dml',arms=ARMS,seq={'before':'XYXYXY','stale':STREAM,'new':STREAM},
                       probe=WATCH[str(q['block'])])
def edit(text):return r.edit(text).replace('bt_tail_probe','bt_tail_watch')
def render(q):
    sql=edit(h.init(q,s.init(q)))
    lines=[edit(text)for text in h.begin()]
    labels=[]
    rng=random.Random(q['tag']+'change')
    keys=s.args(q)
    for a in ARMS:
        lines.append('PREPARE probe%d(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;'%MODE[a])
    for step in ('before','stale','new'):
        lines+=['SET LOCAL lab.path=0;']
        if step=='stale':lines.append(s.append(q))
        if step=='new':lines.append('ANALYZE t;')
        lines+=[h.reset(False)]
        for rep in range(1 if step=='before'else q['reps']):
            arms=ARMS.copy();rng.shuffle(arms)
            for a in arms:
                mode=MODE[a]
                cache='auto' if a=='auto' else 'force_generic_plan'
                lines+=[f'SET LOCAL plan_cache_mode={cache};',f'SET LOCAL lab.path={mode};']
                for j,k in enumerate(q['seq'][step]):
                    cmd,n=keys[k]
                    lines+=[h.s.c.pt.ld.EXPLAIN+f'EXECUTE probe{mode}({cmd});']
                    labels.append([step,a,rep,j,k,n if step!='before'else 0])
    lines+=['SET LOCAL lab.path=0;','DEALLOCATE ALL;','ROLLBACK;']
    return sql,'\n'.join(lines)+'\n',labels
def guest():
    # Physical files may stay extended after rollback. Validate catalog identity and stats.
    src=inspect.getsource(t.guest)
    before="        assert json.loads(sql(PHYS))==rec['physical']"
    assert src.count(before)==1
    src=src.replace(before,"""        rec['after']=json.loads(sql(PHYS))
        assert [i['relfilenode'] for i in rec['after']]==[i['relfilenode'] for i in rec['physical']]""")
    env=dict(vars(t));exec(src,env)
    env['guest'](jobs,render)
def cases():
    for tag,x in t.cases('tail_change',jobs,render):
        z=defaultdict(list);counts=defaultdict(int)
        for (stage,a,i,j,k,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            p=doc['Plan'];mux=p['Node Type']=='Custom Scan'
            counts[a]+=1
            assert p['Actual Rows']==n and doc['NG']+doc['NC']==counts[a]
            assert mux==(a in ('packed','keep'))
            path=t.metric(doc)[0]
            if a!='auto':
                assert doc['Origin']=='G'and doc['VersionG']==doc['Built']==(2 if stage=='new' else 1)
            if mux:
                path=h.s.c.ACT[p['Selected']]
                if stage in ('before','stale'):assert p['A estimate']==p['I estimate']==1
                if stage=='stale':r.verify(x['params'],p,k,a)
                if p['Finished']:assert p['Retained']==n
            z[stage,a,i].append(dict(k=k,n=n,path=path,pe=round((doc['Planning Time']+doc['Execution Time'])*1000),
                origin=doc['Origin'],generation=doc['Built'],xy=(p.get('A estimate'),p.get('I estimate'))))
        yield tag,x,z
def report(xs):
    for stage in ('stale','new'):
        print(stage,[(a,sum(h.price([z[stage,a,i]for i in range(5)])for tag,x,z in xs))for a in ARMS])
        for tag,x,z in xs:
            print(tag,[(a,z[stage,a,0][0]['path'],z[stage,a,0][0]['xy'],z[stage,a,0][0]['generation'],
                      median(z[stage,a,i][0]['pe']for i in range(5)))for a in ('auto','packed','keep')])
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
