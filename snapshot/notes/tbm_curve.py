"""Consecutive memory levels for a fixed physical query and two asymmetric fixtures."""
import sys
from fractions import Fraction
if __package__:
    from . import tbm_policy as p
else:
    import tbm_policy as p
t,c,d=p.t,p.c,p.d
AUX="""SELECT json_agg(ARRAY[split_part(substr(ctid::text,2),',',1)::int,
                 rtrim(split_part(ctid::text,',',2),')')::int,tenant_id,left(a,6)::int,id::int]
                 ORDER BY ctid) AS tids FROM t WHERE id=2 OR left(a,6)::int=1"""
def jobs():
    for j,(b,k,kind) in enumerate([(8,1,'holes'),(8,45,'striped'),(32,45,'striped'),(8,17,'skew'),(32,37,'skew')]):
        tag=f'b{b}-k{k}-{kind}'
        yield tag,dict(c.params(dict(tag=tag,k=k,n=3600,width=320,block=b,layout=kind)),order=p.NAMES[j%3:]+p.NAMES[:j%3])
def fixture(cfg):
    if cfg['layout']=='striped':return d.fixture(cfg)
    k=cfg['k'];b=cfg['block']
    width=cfg['width'];per={8:6,32:24}[b]
    holes=cfg['layout']=='holes'
    pages=1255 if holes else (3159 if b==8 else 1701)
    left='page%256<>0' if holes else 'true'
    right=left if holes else 'page%3<>0'
    return rf"""CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text) WITH (autovacuum_enabled=false,parallel_workers=0);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN,ALTER COLUMN pad SET STORAGE PLAIN;
INSERT INTO t SELECT CASE WHEN lane=2 AND {right} THEN 2 ELSE i+100 END,1+page%{k},
 rpad(lpad((CASE WHEN lane=1 AND {left} THEN 1 ELSE i+100 END)::text,6,'0'),{width},'q'),repeat('x',952)
FROM (SELECT s i, s/{per} page,1+s%{per} lane FROM generate_series(0,{pages*per-1}) s) z ORDER BY i;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
VACUUM (PARALLEL 0,ANALYZE) t;
SELECT 1 / ((count(*)={pages} AND min(n)={per} AND max(n)={per})::int) AS verified FROM
 (SELECT count(*) n FROM t GROUP BY split_part(substr(ctid::text,2),',',1)::int) v \gset
"""
def levels(cfg):
    if cfg['layout']=='holes':return (*range(64,82),16384)
    hi=(225 if cfg['block']==8 else 310) if cfg['layout']=='striped'else (198 if cfg['block']==8 else 293)
    return tuple(sorted({*range(64,81),*range(hi-8,hi+3),*range(86,hi,16),16384}))
def render(cfg):
    args={'zero':d.keys(cfg)['zero']}
    return fixture(cfg)+c.load_hook(),*c.sql(cfg,args,actions=('ai','ia'),mem=levels(cfg))
def cases():
    for tag,x in t.cases('tbm_curve',jobs,render):
        assert x['aux_query']==AUX
        if tag.endswith('holes'):
            pages=[j for j in range(1,1255) if j%256]
            assert [b for b,o,tenant,a,i in x['aux']['tids']if a==1]==pages
            assert [b for b,o,tenant,a,i in x['aux']['tids']if i==2]==pages
        yield tag,x,p.compare(x)
def audit():
    for tag,x,z in cases():
        ms=levels(x['params'])
        print(tag,len(ms))
        for v in p.NAMES:
            b={m:z[v,m,'zero','ai']['b'] for m in ms}
            jumps=[(b[m+1]-b[m],m,b[m],b[m+1])for m in ms if m+1 in b]
            print(v,'sum',sum(b.values()),'positive jumps',sum(q[0]>0 for q in jumps),'max',max(jumps),'min',min(jumps),[b[m]for m in (64,65,75,76)])
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render,AUX)
    else:audit()
