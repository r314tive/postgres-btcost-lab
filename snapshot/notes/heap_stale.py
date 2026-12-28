"""Exchange heap assignments under the same marginal stats. Own disposable table only."""
import sys,inspect
from statistics import median
if __package__:from . import heap_local as m
else:import heap_local as m
hp=m.hp
t=m.t
NAMES=m.NAMES
ARMS=['off','local','unit','mix']
META="""SELECT json_build_array(json_build_object('Plan',json_build_object(
 'kind',stakind5,'extra',stanumbers5,'freq',stanumbers1,
 'vals',(SELECT most_common_vals::text::text[] FROM pg_stats
            WHERE schemaname='public' AND tablename='t' AND attname='a' AND NOT inherited))))
 FROM pg_statistic WHERE starelid='t'::regclass AND staattnum=3 AND NOT stainherit;"""
def jobs():
    qs=dict(hp.twins.jobs())
    for tag,q in qs.items():
        new=q['pair']+('-cluster' if q['layout']=='spread'else'-spread')
        yield tag,dict(q,order=NAMES,after=new,changed=qs[new]['heap_pages'])
def render(q):
    old=hp.fixture(q)
    new=hp.fixture(dict(hp.twins.jobs())[q['after']])
    insert=new[new.index('WITH positions AS'):new.index('CREATE INDEX t_a')]
    check=new[new.index('WITH ranked AS'):new.index('SELECT 1 / ((encode(sha256')]
    lines=["SET max_parallel_workers_per_gather=0;","SET max_parallel_maintenance_workers=0;",
           "SET application_name='lab_collect';","ANALYZE t(a);",META,
           "TRUNCATE t;",insert,"REINDEX TABLE t;","VACUUM (FREEZE, PARALLEL 0) t;",check]
    labels=[['before',None,None,None]]
    for phase in ('stale','fresh'):
        if phase=='fresh':lines+=["SET application_name='lab_collect';","ANALYZE t(a);"]
        lines += [META,'BEGIN ISOLATION LEVEL REPEATABLE READ;',
                  "SET LOCAL work_mem='16384kB';","SET LOCAL plan_cache_mode=force_custom_plan;",
                  "PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;"]
        labels.append([phase,None,None,None])
        for i in (-1,0,1,2):
            for arm in ARMS:
                lines+=["SET LOCAL application_name='lab_"+arm+"';"]
                for k,off in enumerate(q['offsets'],1):
                    lines+=[hp.d.c.pt.ld.EXPLAIN+"EXECUTE probe('"+f's{k:07d}'.ljust(q['width'],'x')+"','"+str(hp.p.ID+43*(off+k))+"');"]
                    labels.append([phase,i,arm,k])
        lines+=['DEALLOCATE probe;','ROLLBACK;']
    return old,'\n'.join(lines)+'\n',labels
def guest():
    src=inspect.getsource(t.guest)
    old="        assert json.loads(sql(PHYS))==rec['physical']"
    assert src.count(old)==1
    src=src.replace(old,"""        rec['after']=json.loads(sql(PHYS))
        def norm(rows):return [{k:v for k,v in row.items()if k not in ('relfilenode','relallvisible')}for row in rows]
        assert norm(rec['after'])==norm(rec['physical']),(rec['after'],rec['physical'])""")
    env=dict(vars(t));exec(src,env)
    env['guest'](jobs,render)
def cases():
    from collections import defaultdict
    for tag,x in t.cases('heap_stale',jobs,render):
        q=x['params'];z=defaultdict(list);occ={}
        def norm(rows):return [{k:v for k,v in row.items()if k not in ('relfilenode','relallvisible')}for row in rows]
        assert norm(x['after'])==norm(x['physical'])
        for (stage,i,arm,k),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            if k is None:
                r=doc['Plan']
                assert r['kind']==m.cost.KIND and r['extra'][0]==q['n']
                occ[stage]={int(key[1:8]):int(n) for key,n in zip(r['vals'],r['extra'][1:],strict=True)}
            else:
                u=hp.d.c.read(doc)
                assert u['n']==1
                if i>=0:z[stage,arm,k].append(u)
        assert occ['before']==occ['stale']
        for k in range(1,9):
            assert occ['before'][k]==q['heap_pages'][k-1] and occ['fresh'][k]==q['changed'][k-1]
        assert len(z)==2*len(ARMS)*8 and all(len(rr)==3 and len({(u['path'],u['b'],u['cost'])for u in rr})==1 for rr in z.values())
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        print(tag,'to',x['params']['after'].split('-')[-1],
              [(a,[sum(z[phase,a,k][0]['b']for k in range(1,9)) for phase in ('stale','fresh')])for a in ARMS])
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
