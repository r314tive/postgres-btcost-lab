"""Elapsed time in server clock, single message with three warm cached plans."""
from statistics import median
from collections import defaultdict
import random,sys
if __package__:
    from . import tbm_policy as p
else:
    import tbm_policy as p
t,c,d=p.t,p.c,p.d
def jobs():
    for tag,q in p.jobs():
        if q['layout']!='striped' or q['k']==450:continue
        vs=q['order']
        yield tag,dict(q,order=vs+vs[::-1],reps=5,loops=3)
def render(q):
    lines=["LOAD '$libdir/bt_bitmap';","SET max_parallel_workers_per_gather=0;",
           "SET plan_cache_mode=force_generic_plan;","BEGIN ISOLATION LEVEL REPEATABLE READ;"]
    labels=[]
    ms=p.limits(q)
    for m in (ms[0],ms[2],ms[3]):
        lines += [f"SET LOCAL work_mem='{m}kB';","SET LOCAL lab.path=5;",
                  "PREPARE probe(text,bigint) AS SELECT count(*) FROM t WHERE a=$1 AND id=$2;"]
        for k in ('zero','full'):
            arg,n=d.keys(q)[k]
            lines.append(c.pt.ld.EXPLAIN+'EXECUTE probe('+arg+');')
            labels.append([m,k,-1,n])
        count=2
        for i in range(q['reps']):
            seq=['full','zero']
            random.Random(q['tag']+str(m)+'-'+str(i)).shuffle(seq)
            for k in seq:
                arg,n=d.keys(q)[k]
                calls=["SELECT set_config('lab.t0',clock_timestamp()::text,false)"]
                calls+=['EXECUTE probe('+arg+')']*q['loops']
                calls+=["SELECT set_config('lab.us',(round(extract(epoch from (clock_timestamp()-current_setting('lab.t0')::timestamptz))*1000000))::text,false)"]
                count+=q['loops']
                lines+=[r' \; '.join(calls)+r' \g /dev/null','SET LOCAL lab.path=0;',
                    """SELECT json_build_array(json_build_object('Plan',json_build_object(
                    'us',current_setting('lab.us')::bigint,'n_generic',generic_plans,'n_custom',custom_plans)))
                   FROM pg_prepared_statements WHERE name='probe';""",'SET LOCAL lab.path=5;']
                labels.append([m,k,i,count])
        lines+=['DEALLOCATE probe;']
    lines+=['ROLLBACK;']
    return d.fixture(q)+c.load_hook(),'\n'.join(lines)+'\n',labels
def cases():
    refs={tag:z for tag,x,z in p.cases()}
    for tag,x in t.cases('tbm_speed',jobs,render):
        ys=defaultdict(list)
        overhead={}
        for part in x['parts']:
            v=part['v']
            for (m,k,i,n),doc in zip(x['labels'],part['plans'],strict=True):
                z=doc['Plan']
                if i==-1:
                    root=z['Plans'][0]
                    assert z['Node Type']=='Aggregate' and root['Node Type']=='Bitmap Heap Scan'
                    ref=refs[tag][v,m,k,'ai']
                    path,blocks,rows=t.metric({'Plan':root})
                    assert (path,rows)==('t_a,t_by_id',n)
                    assert (root['Lossy Heap Blocks'],root['Exact Heap Blocks'])==(ref['lossy'],ref['exact'])
                    # Check extra index accesses on the first cold EXPLAIN
                    # independently for all builds and passes.
                    extra=blocks-ref['b']
                    assert extra==sum(c.B(o)-j[0]for o,j in zip(root['Plans'][0]['Plans'],ref['ix'],strict=True))
                    assert extra==overhead.setdefault((m,k),extra)
                    assert extra==({8:9,32:6}[x['params']['block']] if (m,k)==(64,'zero') else 0)
                else:
                    assert (z['n_generic'],z['n_custom'])==(n,0)
                    assert z['us']>0
                    ys[m,k,v].append(z['us']/x['params']['loops'])
        assert len(ys)==18 and all(len(r)==10 for r in ys.values())
        for m,k in sorted({i[:2]for i in ys}):
            yield tag,m,k,[median(ys[m,k,v])for v in p.NAMES]
def audit():
    xs=list(cases())
    for tag,m,k,r in xs:print(tag,m,k,*[round(t,1)for t in r])
    for key in ('64','edge','exact','all'):
        rows=[r for tag,m,k,r in xs if key in ('all','64' if m==64 else 'edge'if m in (224,309) else 'exact')]
        print(key,len(rows),*[round(sum(col),1)for col in zip(*rows)],*[sum(r[i]<r[0]for r in rows)for i in (1,2)])
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
