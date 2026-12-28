"""No force extension loaded. Separate plans from elapsed 12-call batches."""
from collections import Counter,defaultdict
from statistics import median
import random,sys
if __package__:
    from . import pivot_pair as s
else:
    import pivot_pair as s
c,t,pt=s.c,s.t,s.p.pt
NAMES=['base','bmfloor','bmcharge']
MODES=['auto','force_custom_plan']
ARGS={'Q':"'00000001',1",'rare':"'00001001',1001"}
def jobs():
    tab=dict(s.jobs())
    for side in ('L','R'):
        vs=NAMES if side=='L'else NAMES[::-1]
        tag='n100000-'+side
        yield tag,dict(tab[tag],order=vs+vs[::-1],reps=5,loops=12)
def render(q):
    setup=s.p.fixture(q)
    lines=["SET work_mem='16384kB';","SET max_parallel_workers_per_gather=0;"]
    labels=[]
    for i in range(-2,q['reps']):
        seq=[(m,k)for m in MODES for k in ARGS]
        random.Random(q['world']+str(i)).shuffle(seq)
        for m,k in seq:
            lines+=['SET plan_cache_mode='+m+';','PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;']
            query='EXECUTE probe('+ARGS[k]+')'
            if i==-2:
                for j in range(q['loops']):
                    lines+=[pt.ld.EXPLAIN+query+';',pt.ct.snapshot(j+1)]
                    labels.extend([[i,m,k,j],[i,m,k,'counter']])
            else:
                calls=["SELECT set_config('lab.t0',clock_timestamp()::text,false)"]+[query]*q['loops']
                calls+=["SELECT set_config('lab.us',(round(extract(epoch from (clock_timestamp()-current_setting('lab.t0')::timestamptz))*1000000))::text,false)"]
                lines+=[r' \; '.join(calls)+r' \g /dev/null',
                        """SELECT json_build_array(json_build_object('Plan',json_build_object(
                    'us',current_setting('lab.us')::bigint,'n_generic',generic_plans,'n_custom',custom_plans)))
                   FROM pg_prepared_statements WHERE name='probe';"""]
                labels.append([i,m,k,'us'])
            lines+=['DEALLOCATE probe;']
    return setup,'\n'.join(lines)+'\n',labels
def cases():
    refs={s:x for s,x in zip('LR',next(s.p.cases())[1:])}
    for tag,x in t.cases('pivot_time',jobs,render):
        ys=defaultdict(list);prices={};signatures={}
        side=x['params']['world']
        for part in x['parts']:
            v=part['v'];seen=defaultdict(list)
            for (i,m,k,j),doc in zip(x['labels'],part['plans'],strict=True):
                key=v,m,k
                if j=='us':
                    z=doc['Plan']
                    assert (z['n_generic'],z['n_custom'])==signatures[key]
                    if i>=0:ys[key].append(z['us']/x['params']['loops'])
                elif j=='counter':
                    cnt=pt.ct._counts(doc,len(seen[key]))
                    if len(seen[key])==x['params']['loops']:
                        assert cnt==signatures.setdefault(key,cnt)
                else:
                    r=c.read(doc)
                    assert r['n']==int(k=='rare')
                    if k=='Q' and j>0:assert r['b']==refs[side]['base','native']['prices'][r['path']],(tag,v,m,j,r)
                    seen[key].append(r)
            for key,rs in seen.items():
                prices.setdefault(key,[]).append((Counter(y['path']for y in rs),sum(y['b']for y in rs),sum(y['plan_b']for y in rs)))
        assert len(ys)==12 and all(len(v)==10 for v in ys.values())
        for key in sorted(ys):
            a,b=prices[key];assert a[0]==b[0]
            yield side,*key,signatures[key],a,median(ys[key])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        for row in cases():print(*row[:-1],round(row[-1],1))
