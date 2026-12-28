"""Direct btcostestimate patches on tables with equal recorded statistics.
Vary only assignments to the first column of (tenant_id,id) after the old ANALYZE.
The native arm has lab.path=0. Separate controlled alternatives are measured as well."""
from collections import defaultdict,Counter
from statistics import median
import random,sys
if __package__:from . import tail_stale as s
else:import tail_stale as s
c=s.h.s.c
t=s.t
NAMES=['base','btcount','btspan']
ARM=['native','a','i','ba','bi','ai','ia','seq']
SIZES=[8,24,64,160,400,1024,2391,4096]
DESIGN=[(8,7,160),(32,13,328),(8,73,112),(32,111,184),(8,293,136)]
def jobs():
    for b,k,w in DESIGN:
        for layout in ('pile','fan','grow'):
            tag=f'native-b{b}-k{k}-w{w}-{layout}'
            order=NAMES.copy();random.Random(tag).shuffle(order)
            yield tag,dict(tag=tag,k=k,initial=4*k,n=32768,width=w,block=b,layout=layout,order=order,
                           arms=ARM,sizes=SIZES,reps=3,hook=c.LIB,hook_build=c.BUILD)
def fixture(q):
    n,k,w=q['n'],q['k'],q['width']
    chunks=[];off=0
    for j,cnt in enumerate(q['sizes'],1):
        chunks.append(f'WHEN i<={off+cnt} THEN {j}')
        off+=cnt
    tenant={'pile':'1','fan':f'1+(i-1)%{k}','grow':f'1+(i-1)%{n//4}'}[q['layout']]
    expected=n//4 if q['layout']=='grow' else k
    # Keep one queried id per group, on tenant 1. Empty out the two old
    # indexes before building the final shapes by rebuilding both together.
    sql=s.init(q)+rf"""WITH extra AS (
    SELECT i, CASE {' '.join(chunks)} ELSE 900 END AS akey
    FROM generate_series(1,{n-q['initial']}) i
), mark AS (
    SELECT i,akey,row_number() OVER(PARTITION BY akey ORDER BY i) AS rn FROM extra
)
INSERT INTO t SELECT 3100000019::bigint+43*CASE WHEN rn=1 THEN akey ELSE 100000+i END,
       CASE WHEN rn=1 THEN 1 ELSE {tenant} END,
       rpad('s'||lpad(akey::text,7,'0'),{w},'x'),repeat('z',140)
       FROM mark ORDER BY hashint4(i+147),i;
REINDEX TABLE t;
VACUUM (PARALLEL 0) t;
ANALYZE t(a,id);
SELECT 1 / ((count(*)={n} AND count(DISTINCT id)={n}
    AND count(DISTINCT tenant_id)={expected})::int) AS shape_ok FROM t \gset
SELECT 1 / ((n_distinct=-0.25 AND cardinality(most_common_freqs)={k})::int)
    AS prior_ok FROM pg_stats WHERE tablename='t' AND attname='tenant_id' AND NOT inherited \gset
"""
    return sql+c.load_hook()
def batch(q):
    rng=random.Random(q['tag']+'measure')
    lines=["LOAD '$libdir/bt_bitmap';","SET max_parallel_workers_per_gather=0;",
           "BEGIN ISOLATION LEVEL REPEATABLE READ;","SET LOCAL work_mem='16384kB';",
           "SET LOCAL plan_cache_mode=force_custom_plan;",
           "PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;"]
    labels=[]
    for rep in range(-1,q['reps']):
        seq=[(a,j)for a in q['arms']for j in range(1,len(q['sizes'])+1)]
        rng.shuffle(seq)
        for a,j in seq:
            lines+=['SET LOCAL lab.path=%d;'%c.ACT.index(a),c.pt.ld.EXPLAIN+'EXECUTE probe('+s.bind(q,j)+');']
            labels.append([a,j,rep])
    lines+=['DEALLOCATE probe;','ROLLBACK;']
    return '\n'.join(lines)+'\n',labels
def render(q):return fixture(q),*batch(q)
def observe(x):
    z=defaultdict(list)
    for part in x['parts']:
        for (arm,k,i),doc in zip(x['labels'],part['plans'],strict=True):
            u=s.h.s.measure(doc,arm,1)
            u.update(pe=round(u['us']+u['prep']))
            if i>=0:z[part['v'],k,arm].append(u)
    for k in range(1,len(x['params']['sizes'])+1):
        for v in x['params']['order']:
            for a in x['params']['arms']:
                rr=z[v,k,a]
                assert len(rr)==x['params']['reps']
                assert len({(u['path'],u['cost'],u['n'],u['b'])for u in rr})==1
                u=rr[0]
                control=z['base',k,u['path']][0]
                assert (u['b'],u['search'])==(control['b'],control['search'])
    return z
def cases():
    for tag,x in t.cases('quota_plain',jobs,render):yield tag,x,observe(x)
def report(xs):
    for tag,x,z in xs:
        q=x['params']
        print(tag,x['physical'][-1]['relpages'],[(v,z[v,1,'i'][0]['cost'],','.join(z[v,k,'native'][0]['path']for k in range(1,9)))for v in NAMES],
              z['base',1,'i'][0]['b'],z['base',1,'i'][0]['search'])
    for v in NAMES:
        rr=[(tag,k,z[v,k,'native'],z['base',k,'native'])for tag,x,z in xs for k in range(1,9)]
        print(v,len(rr),sum(u[0]['b']for _,_,u,_ in rr),sum(median(r['pe']for r in u)for _,_,u,_ in rr),
              sum(u[0]['b']<b[0]['b']for _,_,u,b in rr),sum(u[0]['b']>b[0]['b']for _,_,u,b in rr),
              max((u[0]['b']/b[0]['b'],t,k)for t,k,u,b in rr))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
