"""Fresh adversarial append shapes, all distinct at ANALYZE. No tuning on this set."""
import sys
from fractions import Fraction
from collections import defaultdict
if __package__:
    from . import surplus as s
else:
    import surplus as s
t=s.t
def jobs():
    for b,w,k in [(8,320,1),(32,968,1),(8,280,45),(8,1000,225)]:
        for i,shape in enumerate(('text','id','uniform','compact','dual')):
            tag=f'b{b}-w{w}-k{k}-{shape}'
            yield tag,dict(tag=tag,block=b,k=k,width=w,shape=shape,order=['base','surplus'][::1 if i%2 else -1])
def render(p):
    w,k,shape=p['width'],p['k'],p['shape']
    new_a="rpad('015001',%d,'q')"%w if shape=='text' else "rpad(lpad(i::text,6,'0'),%d,'q')"%w
    if shape in ('compact','dual'):new_a=f"CASE WHEN i=15001 THEN {new_a} ELSE i::text END"
    id_sql='15001' if shape in ('id','dual') else 'i'
    setup=rf"""CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text) WITH (autovacuum_enabled=false);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN,ALTER COLUMN pad SET STORAGE PLAIN;
SELECT setseed(.169) \g /dev/null
INSERT INTO t SELECT i,1+(i-1)%{k}, rpad(lpad(i::text,6,'0'),{w},'q'),repeat('x',980)
    FROM generate_series(1,15000) i ORDER BY random(),i;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
ALTER TABLE t ALTER COLUMN a SET STATISTICS 200;
ANALYZE t;
INSERT INTO t SELECT {id_sql},1+(i-1)%{k},{new_a},repeat('x',980) FROM generate_series(15001,19500) i;
VACUUM t;
SELECT 1 / ((count(*)=19500 AND count(*) FILTER(WHERE id=15001 AND a=rpad('015001',{w},'q'))=1)::int) AS verified FROM t \gset
"""
    lines=[];labels=[]
    for arm in ['key','id','custom','generic']:
        mode='custom' if arm=='custom' else 'generic'
        lines+=['SET plan_cache_mode=force_'+mode+'_plan;','PREPARE isolated(text,bigint) AS '+s.cp.routing.statement(arm)+';']
        for key,g,i in [('target',15001,15001),('old',9000,9000),('absent',39999,9000)]:
            call=f"EXECUTE isolated(rpad('{g:06d}',{w},'q'),{i})"
            lines.append(call+r' \g /dev/null')
            for rep in range(2):
                lines+=['EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY ON, FORMAT JSON) '+call+';']
                labels.append([arm,key,rep])
        lines+=['DEALLOCATE isolated;']
    return setup,'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in t.cases('growth_swap',jobs,render):
        results={}
        for part in x['parts']:
            v=part['v']
            for (arm,k,i),doc in zip(x['labels'],part['plans']):
                path,b,n=t.metric(doc)
                assert n==int(k!='absent')
                if arm in ('key','id'):
                    assert path==('t_a' if arm=='key' else 't_by_id')
                row=(path,b,doc['Plan']['Total Cost'])
                assert results.setdefault((v,k,arm),row)==row
        for k in ('target','old','absent'):
            for arm in ('key','id'):
                assert results['base',k,arm][:2]==results['surplus',k,arm][:2]
        yield tag,x,results
def audit():
    groups=defaultdict(list)
    for tag,x,z in cases():
        print(tag,s.excess(x),*[z[v,'target',arm][1] for v,arm in [('base','key'),('base','id'),('base','custom'),('surplus','custom')]])
        for v in ('base','surplus'):
            for mode in ('custom','generic'):
                for k in ('target','old','absent'):
                    best=min(z[v,k,u][1] for u in ('key','id'))
                    path,b,cost=z[v,k,mode]
                    groups[v,mode].append((Fraction(b,best),tag,k,b,best,path))
    for k,rs in groups.items():print(k,len(rs),sum(r[3]for r in rs),sum(r[4]for r in rs),max(rs))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
