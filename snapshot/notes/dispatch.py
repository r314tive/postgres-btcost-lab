"""Static and guarded plans with truly absent keys and nulls; no edits to guest.py."""
import sys,random,statistics
from fractions import Fraction
from collections import defaultdict,Counter
if __package__:
    from . import triallab as t,freshkeys as f
else:
    import triallab as t,freshkeys as f
NAMES=['base','mixfast']
ACTIONS=['generic','guard','split','barrier','custom']
CONTROLS=['t_a','t_by_id','t_x','t_u','seq']
KEYS=['peak','twice','tail','one','absent','mismatch','null']
def jobs():
    for tag,b,p in f.jobs():
        if not tag.endswith('skew-g'):continue
        order=NAMES.copy()
        random.Random('dispatch-'+tag).shuffle(order)
        yield tag,dict(tag=tag,block=b,setting=p,reps=2,order=order)
def arms(action):
    std="SELECT id FROM t WHERE a=$1 AND id=$2"
    if action=='guard':return std+" AND $1 IS NOT NULL AND $2 IS NOT NULL"
    if action not in ('split','barrier'):return std
    high="SELECT id FROM t WHERE $1=:'hot'::text AND a=:'hot'::text AND id=$2"
    low=std if action=='split' else "SELECT id FROM (SELECT id FROM t WHERE a=$1 OFFSET 0) lo WHERE id=$2"
    return high+" UNION ALL "+low+" AND $1<>:'hot'::text"
def render(p):
    cfg=p['setting']
    load,_=f.render(cfg)
    n,h=cfg['n'],cfg['peak_rows']
    lines=[f"SET random_page_cost = {cfg['rpc']};",
           r"SELECT (most_common_vals::text::text[])[1] AS hot FROM pg_stats WHERE schemaname='public' AND tablename='t' AND attname='a' AND NOT inherited \gset",
           r"SELECT 1 / ((a=:'hot'::text)::int) AS verified FROM t WHERE id=1 \gset"]
    ids=dict(peak=1,twice=h+1,tail=h+3,one=n)
    for k,i in ids.items():lines.append(rf"SELECT a AS k_{k} FROM t WHERE id={i} \gset")
    values={k:f":'k_{k}',{i}" for k,i in ids.items()}
    values.update(absent=f"'not-in-the-table',{n}",mismatch=f":'k_peak',{n}",null=f"NULL,{n}")
    labels=[]
    for action in ACTIONS+CONTROLS:
        lines.append('BEGIN;')
        lines.append(f"SET LOCAL plan_cache_mode = force_{'custom' if action=='custom' else 'generic'}_plan;")
        if action=='seq':
            lines+=['SET LOCAL enable_indexscan=off;','SET LOCAL enable_indexonlyscan=off;','SET LOCAL enable_bitmapscan=off;']
        elif action in CONTROLS:
            lines+=['DROP INDEX '+', '.join(i for i in CONTROLS[:-1] if i!=action)+';','SET LOCAL enable_seqscan=off;']
        lines.append('PREPARE probe(text,bigint) AS '+arms(action)+';')
        for k,arg in values.items():
            cmd='EXECUTE probe('+arg+')'
            lines.append(cmd+r" \g /dev/null")
            for rep in range(p['reps'] if action in ACTIONS else 1):
                lines.append('EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) '+cmd+';')
                labels.append([action,k,rep])
        lines+=['DEALLOCATE probe;','ROLLBACK;']
    return load,'\n'.join(lines)+'\n',labels
def summarize(x):
    z={}
    for part in x['parts']:
        v=part['v']
        seen=defaultdict(list)
        for (action,key,rep),doc in zip(x['labels'],part['plans']):
            name,b,rows=t.metric(doc)
            assert rows==int(key in ('peak','twice','tail','one')),(action,key,rows)
            if action in CONTROLS:assert name==action,(action,key,name)
            active=[n.get('Index Name',n['Node Type']) for n in t.nodes(doc['Plan']) if n.get('Actual Loops',0)>0 and ('Index Name' in n or n['Node Type']=='Seq Scan')]
            seen[(action,key)].append((b,tuple(active),doc['Execution Time'],doc['Planning Time']))
        z[v]={}
        for key in KEYS:
            best=min(seen[a,key][0][0] for a in CONTROLS)
            q={}
            for action in ACTIONS+CONTROLS:
                ys=seen[action,key]
                assert len({(i[0],i[1]) for i in ys})==1,(action,key,ys)
                b=ys[0][0]
                q[action]=dict(b=b,path=ys[0][1],best=best,r=Fraction(b,best) if best else None,ms=statistics.median(i[2] for i in ys))
                if action in ('split','barrier') and key=='null':assert not q[action]['path'] and b==0
            z[v][key]=q
    return z
def cases():
    for tag,x in t.cases('dispatch',jobs,render):
        yield tag,x,summarize(x)
def audit():
    rows=list(cases())
    for v in NAMES:
        for a in ACTIONS:
            obs=[(tag,k,q[a]) for tag,x,z in rows for k,q in z[v].items()]
            valid=[(y['r'],tag,k) for tag,k,y in obs if y['r'] is not None]
            print(v,a,len(obs),sum(y['b'] for tag,k,y in obs),max(valid),'sum B on zero minima',sum(y['b'] for tag,k,y in obs if y['r'] is None))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
