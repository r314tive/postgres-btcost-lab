"""Fixed-width heap rows, equal marginals, unequal cost of the same text operator."""
from collections import defaultdict
from statistics import median
import random,sys
if __package__:
    from . import clock_hold as h
else:
    import clock_hold as h
s=h.s
t=s.t
NAMES=['base']
SIZES=[132,388,772,996]
def jobs():
    for b,y in [(8,1500),(8,3000),(32,1500),(32,3000)]:
        for j in (0,1):
            tag=f'w{b}-{y}-{j}'
            yield tag,dict(tag=tag,block=b,order=NAMES,reps=9,rev=j,y=y,suite='width',hook=h.PLUGIN[str(b)])
def render(q):
    widths=SIZES[::-1] if q['rev'] else SIZES
    y=q['y']
    load=f"""SET max_parallel_workers_per_gather=0;
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text)
    WITH (autovacuum_enabled=false,parallel_workers=0);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
WITH w AS (SELECT g,(ARRAY{widths})[g] AS width FROM generate_series(1,4)g)
INSERT INTO t
SELECT CASE WHEN r<={y} THEN g ELSE 0 END,1,rpad(g::text,width,'t'),rpad('p',1760-width,'w')
  FROM w CROSS JOIN generate_series(1,6000)r ORDER BY r,g;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
ALTER TABLE t ALTER COLUMN a SET STATISTICS 400, ALTER COLUMN id SET STATISTICS 400;
VACUUM (ANALYZE, PARALLEL 0) t;
"""+s.c.load_hook().replace('bt_bitmap','bt_clock').replace(s.c.LIB,q['hook'])
    labels=[];lines=s.begin();lines[0]=lines[0].replace('bt_bitmap','bt_clock')
    lines+=["SET LOCAL work_mem='16384kB';","PREPARE solo(bigint) AS SELECT id FROM t WHERE id=$1;"]
    rng=random.Random(q['tag']+'width')
    seq=[(g,a)for g in range(1,5)for a in [*s.ARMS,'transfer','solo']]
    for i in range(-1,q['reps']):
        rng.shuffle(seq)
        for g,a in seq:
            width=widths[g-1]
            if a=='solo':
                lines+=["SET LOCAL lab.path=0;","SET LOCAL enable_seqscan=off;","SET LOCAL enable_bitmapscan=off;",
                        "SET LOCAL enable_indexonlyscan=off;",s.c.pt.ld.EXPLAIN+f"EXECUTE solo({g});",
                        "SET LOCAL enable_seqscan=on;","SET LOCAL enable_bitmapscan=on;","SET LOCAL enable_indexonlyscan=on;"]
            else:
                lines += [f'SET LOCAL lab.path={h.ARMS.index(a)};',
                          s.c.pt.ld.EXPLAIN+f"EXECUTE probe(rpad('{g}',{width},'t'),{g});"]
            labels.append([16384,g,a,i,width,y])
    lines+=['DEALLOCATE solo;','DEALLOCATE probe;','ROLLBACK;']
    return load,'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in t.cases('clock_width',jobs,render):
        z=defaultdict(list)
        for (m,g,a,i,width,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            if i<0:continue
            u=s.measure(doc,'native' if a=='transfer' else 'i' if a=='solo' else a,n)
            assert not u['reads']
            z[g,a].append(u)
        yield tag,x,z
def report():
    if __package__:from . import clock_model as w
    else:import clock_model as w
    for tag,x,z in cases():
        widths=SIZES[::-1] if x['params']['rev']else SIZES
        cov=w.covariates(x)
        print(tag,set(cov.values()))
        for g,width in enumerate(widths,1):
            t={a:median(q['us']for q in z[g,a])for a in s.c.CTRL}
            solo=median(q['us']for q in z[g,'solo'])
            path=z[g,'transfer'][0]['path']
            rule=w.choose({'inputs':cov[16384,g],'plan':{a:w.proxy(a,cov[16384,g])for a in s.c.CTRL}},w.rates(),'transfer')
            print(g,width,*(z[g,a][0]['b']for a in ('a','i','solo')),*(round(t[a])for a in ('a','i')),round(solo),
                  round(t['i']-solo),min(t,key=t.get),round(min(t.values())),z[g,'native'][0]['path'],path,rule)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report()
