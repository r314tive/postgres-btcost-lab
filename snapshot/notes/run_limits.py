"""Independent marginals with an adversarial tenant prefix."""
import random,sys
if __package__:
    from . import run_heap as rh
else:
    import run_heap as rh
t,c=rh.t,rh.c
NAMES=['base','bmshrink','bmrange','bmfrechet']
def jobs():
    for b in (8,32):
        for d in ('on','off'):
            for k in ('front','back','mix'):
                tag=f'b{b}-{d}-{k}'
                vs=NAMES[:];random.Random(tag).shuffle(vs)
                yield tag,dict(c.params(dict(tag=tag,block=b,dedup=d,suite=k)),order=vs)
def setup(p):
    order={'front':'j','back':'j DESC','mix':'hashint4(j),j'}[p['suite']]
    dedup=p['dedup']
    return f"""
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text COLLATE "C" NOT NULL,pad text NOT NULL);
INSERT INTO t SELECT CASE WHEN j<=65000 OR j BETWEEN 70001 AND 85000 THEN 42 ELSE 43 END,
    CASE WHEN j<=45000 THEN 2 ELSE 1 END,
    CASE WHEN j<=45000 OR j>70000 THEN 'x' ELSE 'y' END, repeat('p',120)
    FROM generate_series(1,100000) g(j) ORDER BY {order};
CREATE INDEX t_a ON t(a) WITH (deduplicate_items={dedup});
CREATE INDEX t_by_id ON t(tenant_id,id) WITH (deduplicate_items={dedup});
ALTER TABLE t ALTER COLUMN a SET STATISTICS 1000;
ALTER TABLE t ALTER COLUMN tenant_id SET STATISTICS 1000;
ALTER TABLE t ALTER COLUMN id SET STATISTICS 1000;
VACUUM(ANALYZE,PARALLEL 0) t;
"""
def render(p):
    args={'both':("'x',42",60000),'rare':("'y',43",5000)}
    return setup(p)+c.load_hook(),*rh.h.trace(*c.sql(p,args,mem=(16384,)))
def cases():
    for tag,x in t.cases('run_limits',jobs,render):
        z=rh.summary(x)
        rh.h.annotate(z,z)
        for part in x['parts']:
            v=part['v']
            for (m,arm,k,i,n),doc in zip(x['labels'],part['plans'],strict=True):
                if arm in ('ai','ia'):
                    z[v,m,k,arm]['androws']=doc['Plan']['Plans'][0]['Plan Rows']
        yield tag,x,z
def report(xs):
    for tag,x,z in xs:
        for k in ('both','rare'):
            rows=[]
            for v in NAMES:
                a=z[v,16384,k,'ai'];r=z[v,16384,k,'native']
                rows.append((a['androws'],r['path'],r['b'],a['joint'][:1]))
            print(tag,k,rows)
    rh.p.table(xs,names=NAMES)
if __name__=='__main__':
    if '--guest' in sys.argv:rh.guest(jobs,render)
    else:report(list(cases()))
