"""Fresh, growing and over-width text values with several hot groups, not just one."""
import sys,random
from collections import Counter,defaultdict
from fractions import Fraction
if __package__:
    from . import cache_long as lng
else:
    import cache_long as lng
t,c=lng.t,lng.c
NAMES=['base','hotgate','hotmemo','riskall']
FREQ=(5200,3100,1900,1500,1300,1100,900,740,620,510,420,340,270,210,160,119)
# 1-indexed TIDs are assigned independently of the shuffled heap order.
KEYS=('H','S','E','L','T','C','A')
STARTS=('second','eighth','last','append','cold','switch')
MODES=c.MODES
DESIGN=((8,96,60,4),(32,320,90,4),(8,1000,230,4),(32,1000,310,1.1),(8,1060,125,1.1),(8,320,1,4))
def schedule(label):
    if label=='refs':return ''.join(KEYS)*3
    if label=='switch':return 'HSELTCAH'*5
    k={'second':'S','eighth':'E','last':'L','append':'T','cold':None}[label]
    return 'H'*5+(k*35 if k else ('CA'*18)[:35])
def jobs():
    for j,(b,w,k,rpc) in enumerate(DESIGN):
        for stale in (False,True):
            tag=f'm{j+1}-b{b}-w{w}-k{k}-stale{int(stale)}'
            vs=NAMES.copy();random.Random('gate-'+tag).shuffle(vs)
            yield tag,dict(tag=tag,block=b,k=k,width=w,rpc=rpc,n=22000,extra=6100,stale=stale,order=vs)
def args(p):
    for name,g in [('H',0),('S',1),('E',7),('L',15)]:
        yield name,g,1+sum(FREQ[:g])
    yield 'T',p['n'],p['n']+1
    yield 'C',p['n']-1,p['n']-1
    yield 'A',999999,p['n']-1
def fixture(p):
    n,k,w,e=p['n'],p['k'],p['width'],p['extra']
    chunks=' '.join(f'WHEN i<={sum(FREQ[:j+1])} THEN {j}' for j in range(len(FREQ)))
    return rf"""CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text) WITH (autovacuum_enabled=false);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN,ALTER COLUMN pad SET STORAGE PLAIN;
SELECT setseed(.229) \g /dev/null
INSERT INTO t SELECT i,1+(i-1)%{k}, rpad(lpad((CASE {chunks} ELSE i END)::text,6,'0'),{w},'q'),repeat('x',980)
    FROM generate_series(1,{n}) i ORDER BY random(),i;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
ALTER TABLE t ALTER COLUMN a SET STATISTICS 200;
{'ANALYZE t;' if p['stale'] else ''}
INSERT INTO t SELECT i,1+(i-1)%{k}, rpad('{n:06d}',{w},'q'),repeat('x',980) FROM generate_series({n+1},{n+e}) i;
VACUUM t;
{'' if p['stale'] else 'ANALYZE t;'}
SELECT 1 / ((count(*)={n+e} AND count(distinct id)={n+e} AND count(DISTINCT a)={n-sum(FREQ)+len(FREQ)}
 AND min(octet_length(a))={w} AND max(octet_length(a))={w})::int) AS verified FROM t \gset
"""
AUX="""SELECT cardinality(most_common_freqs) AS m,
 ARRAY(SELECT left(a,6) FROM unnest(most_common_vals::text::text[]) a) AS names,
 most_common_freqs AS freqs, n_distinct AS d
 FROM pg_stats WHERE schemaname='public' AND tablename='t' AND attname='a' AND NOT inherited"""
def render(p):
    load=fixture(p)
    lines=[f"SET random_page_cost = {p['rpc']};"]
    keys={}
    for name,g,i in args(p):
        key=f"rpad('{g:06d}',{p['width']},'q')"
        size=FREQ[g] if g<len(FREQ) else 0 if name=='A' else p['extra']+1 if name=='T' else 1
        lines.append(rf"SELECT 1 / ((count(*)={size} AND count(*) FILTER(WHERE id={i})={int(size>0)})::int) AS ok FROM t WHERE a={key} \gset")
        keys[name]=f'{key},{i}'
    return compile_probes(p,load,lines,keys)
def compile_probes(p,load,lines,keys):
    labels=[]
    trials=[(MODES[1],'refs'),(MODES[2],'refs')]+[('auto',s) for s in STARTS]
    random.Random(p['tag']).shuffle(trials)
    for mode,start in trials:
        lines+=[f"SET plan_cache_mode = {mode};","PREPARE probe(text,bigint) AS SELECT id FROM t WHERE a=$1 AND id=$2;",c.snapshot(0)]
        labels.append(['counters',mode,start,0,None])
        for pos,k in enumerate(schedule(start),1):
            lines+=['EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) EXECUTE probe('+keys[k]+');',c.snapshot(pos)]
            labels.extend([['execution',mode,start,pos,k],['counters',mode,start,pos,k]])
        lines+=['DEALLOCATE probe;']
    return load,'\n'.join(lines)+'\n',labels
import types
measure=types.FunctionType(c.observations.__code__,dict(vars(c),schedule=schedule,KEYS={k:('absent' if k=='A' else k) for k in KEYS}))
# cachetrial expects the human-readable label "absent" in metadata for that case.
def sql(p):
    load,probe,labels=render(p)
    for y in labels:
        if y[-1]=='A':y[-1]='absent'
    return load,probe,labels
def summarize(x,warm=False):
    obs=defaultdict(list)
    started=set()
    for r in measure(x):
        r['first']=r['v'] not in started
        started.add(r['v'])
        obs[r['v'],r['mode'],r['start']].append(r)
    refs={}
    for v in x['params']['order']:
        for m in MODES[1:]:
            for k in KEYS:
                name=k if k!='A' else 'absent'
                rs=[r for r in obs[v,m,'refs'] if r['key']==name]
                assert len(rs)==3 and len({(r['cost'],r['path']) for r in rs})==1
                assert all(r['b']==rs[-1]['b'] or (not warm and r['first']) for r in rs)
                refs[v,m,name]=rs[-1]
        for s in STARTS:
            assert len(obs[v,'auto',s])==40
            for r in obs[v,'auto',s]:
                other=refs[v,'force_'+r['chosen']+'_plan',r['key']]
                assert all(r[j]==other[j] for j in ('path','cost'))
                assert r['b']==other['b'] or (not warm and r['first'])
    return obs,refs
def cases():
    for tag,x in t.cases('cache_multi',jobs,sql):
        assert x['aux_query']==AUX
        yield tag,x,*summarize(x)
def audit():
    xs=list(cases())
    for tag,x,z,refs in xs:
        print(tag,x['aux']['m'],*[sum(y['b']for k in STARTS for y in z[v,'auto',k])for v in NAMES])
    for v in NAMES:
        rows=[(tag,x,k,z[v,'auto',k],refs) for tag,x,z,refs in xs for k in STARTS]
        def rel(y):
            tag,x,k,ys,refs=y
            b=sum(r['b'] for r in ys)
            m=sum(min(refs[v,arm,r['key']]['b']for arm in MODES[1:]) for r in ys)
            return Fraction(b,m),tag,k,b,m
        print(v,len(rows),sum(r['b'] for _,_,_,ys,_ in rows for r in ys),sum(ys[-1]['generic'] for _,_,_,ys,_ in rows),max(map(rel,rows)))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,sql,AUX)
    else:audit()
