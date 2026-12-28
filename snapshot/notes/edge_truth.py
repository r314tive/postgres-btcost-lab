"""Adversary against filling a zero horizon using the other, earlier stream."""
import random,sys
if __package__:
    from . import edge_replay as e
else:
    import edge_replay as e
c,t=e.c,e.t
NAMES=['base','bmshrink','bmflip','bmleaf','bmturn','bmends','bmagree','bmspan']
def jobs():
    for b in (8,32):
        for d in ('off','on'):
            for w,n in ((100,2800),(436,960),(436,5200)):
                tag=f'b{b}-{d}-w{w}-n{n}'
                vs=NAMES[:];random.Random(tag).shuffle(vs)
                yield tag,dict(c.params(dict(tag=tag,block=b,dedup=d,width=w,n=n,suite='packed')),order=vs)
def setup(p):
    n=p['n']
    return rf"""
SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text)
    WITH (autovacuum_enabled=false,parallel_workers=0);
INSERT INTO t SELECT CASE WHEN j<=102000 THEN 1 ELSE 2 END,1,
    CASE WHEN j>{60000} AND j<={60000+n} THEN '00000001'
         WHEN j>{102000} AND j<={102000+n} THEN '00000002'
         ELSE lpad((1000+((hashint8(j)::bigint+2147483648)%90000000))::text,8,'0') END,repeat('w',{p['width']})
    FROM generate_series(1,120000) g(j) ORDER BY j;
CREATE INDEX t_a ON t(a) WITH (deduplicate_items={p['dedup']});
CREATE INDEX t_by_id ON t(tenant_id,id) WITH (deduplicate_items={p['dedup']});
ALTER TABLE t ALTER COLUMN a SET STATISTICS 500;
ALTER TABLE t ALTER COLUMN id SET STATISTICS 500;
ALTER TABLE t ALTER COLUMN tenant_id SET STATISTICS 500;
VACUUM (ANALYZE,PARALLEL 0) t;
"""
def args(q):return {'full':("'00000001',1",q['n']),'none':("'00000002',1",0)}
def render(q):
    return setup(q)+c.load_hook(),*e.h.h.trace(*c.sql(q,args(q),mem=(16384,)))
def cases():
    for tag,x in t.cases('edge_truth',jobs,render):
        z=e.summary(x)
        e.h.h.annotate(z,z)
        yield tag,x,z
def report(xs):
    e.p.table(xs,names=NAMES)
    for k in ('full','none'):
        e.p.table(xs,k,lambda r:r['k']==k,NAMES)
        for tag,x,z in xs:
            r=z['bmends',16384,k,'native']
            print(tag,k,r['prices'],r['merges'][:1],[(v,z[v,16384,k,'native']['b'])for v in NAMES])
if __name__=='__main__':
    if '--guest'in sys.argv:e.guest(jobs,render)
    else:report(list(cases()))
