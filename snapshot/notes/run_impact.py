"""No EXPLAIN ANALYZE. Counters and predicate locks caused by planning alone."""
import random,sys
from collections import Counter
if __package__:
    from . import run_data as d,triallab as t
else:
    import run_data as d,triallab as t
NAMES=['base','bmshrink','bmrange','bmfrechet']
def jobs():
    for tag,q in d.jobs():
        if q['layout']!='a_head' or q['width']not in (604,244):continue
        vs=NAMES[:];random.Random(tag).shuffle(vs)
        yield tag,dict(q,order=vs,loops=12)
STATS=r"""SELECT pg_stat_force_next_flush() \g /dev/null
SELECT pg_stat_clear_snapshot() \g /dev/null
SELECT json_build_array(json_build_object('Plan',json_object_agg(i.indexrelname,
 json_build_array(coalesce(i.idx_scan,0),i.idx_tup_read,i.idx_tup_fetch,j.idx_blks_hit+j.idx_blks_read))))
FROM pg_stat_user_indexes i JOIN pg_statio_user_indexes j ON i.indexrelid=j.indexrelid WHERE i.relname='t';"""
LOCKS="""SELECT json_build_array(json_build_object('Plan',json_build_object(
 'predicate',coalesce((SELECT json_agg(json_build_array(relation::regclass::text,locktype,page)
     ORDER BY relation,locktype,page) FROM pg_locks WHERE pid=pg_backend_pid() AND mode='SIReadLock'
     AND relation IN ('t'::regclass,'t_a'::regclass,'t_by_id'::regclass)),'[]'::json),
 'generic',generic_plans,'custom',custom_plans))) FROM pg_prepared_statements WHERE name='probe';"""
def render(q):
    args={k:v[0]for k,v in d.keys(q).items()if k in ('zero','hidden')}
    args['rare']=f"rpad('0300001',{q['width']},'v'),{6500000+29*300001}"
    lines=['SET max_parallel_workers_per_gather=0;']
    labels=[]
    for mode in ('force_custom_plan','auto','force_generic_plan'):
        for k,arg in args.items():
            lines+=['SET plan_cache_mode='+mode+';',STATS,
                    'BEGIN ISOLATION LEVEL SERIALIZABLE;',
                    'PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;']
            labels.append([mode,k,'before'])
            for i in range(q['loops']):
                lines+=['EXPLAIN (FORMAT JSON,BUFFERS ON) EXECUTE probe('+arg+');']
                labels.append([mode,k,i])
            lines+=[LOCKS,'DEALLOCATE probe;','COMMIT;',STATS]
            labels.extend([[mode,k,'locks'],[mode,k,'after']])
    return d.fixture(q),'\n'.join(lines)+'\n',labels
def cases(prefix='run_impact',generate=jobs,script=render):
    for tag,x in t.cases(prefix,generate,script):
        for part in x['parts']:
            v=part['v']
            for (m,k,l),doc in zip(x['labels'],part['plans'],strict=True):
                z=doc['Plan']
                if l=='before':
                    before=z;bs=[]
                elif l=='locks':
                    locks=z['predicate'];g=z['generic'];n=z['custom']
                    assert g+n==len(bs)==x['params']['loops']
                elif l=='after':
                    diff=[[a-b for a,b in zip(z[key],before[key],strict=True)]for key in ('t_a','t_by_id')]
                    assert all(min(a)>=0 and a[2]==0 for a in diff)
                    yield tag,v,m,k,n,g,diff,locks,bs
                else:
                    assert 'Actual Rows' not in z
                    bs.append(sum(doc.get('Planning',{}).get('Shared '+key+' Blocks',0)for key in ('Hit','Read')))
def report(xs,names=NAMES):
    for v in names:
        for mode in ('force_custom_plan','auto','force_generic_plan'):
            rows=[r for r in xs if r[1:3]==(v,mode)]
            print(v,mode,len(rows),sum(r[4]for r in rows),
                 [sum(a[i]for r in rows for a in r[6])for i in range(4)],
                 Counter(len(r[7])for r in rows))
    for r in xs:
        if r[1]=='bmfrechet'and r[2]=='force_custom_plan':print(*r)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
