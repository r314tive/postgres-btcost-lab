"""Vary one outlier's length or a column's output budget. Same heap for all builds."""
import sys,random,statistics
from collections import Counter
if __package__:
    from . import statsbench as b
else:
    import statsbench as b
NAMES=['base','widecap','mixcap','reuse','bytecap']
STEP=b.STEP.replace('p.correlation,',r"""p.correlation,
         array_position(p.most_common_vals::text::text[], :'qa'::text) AS mcv_index,
         coalesce((SELECT sum(octet_length(u)+4) FROM unnest(p.most_common_vals::text::text[]) u),0) AS mbytes,
         coalesce((SELECT sum(octet_length(u)+4) FROM unnest(p.histogram_bounds::text::text[]) u),0) AS hbytes,""")
def jobs():
    refs=dict(b.jobs())
    for tag in ('third','thin','oversize','sixteen','half','uniform','random','long','unique','late','packed','order1','order2'):
        p=refs.get(tag,refs['third']).copy()
        p.update(tag=tag,reps=8 if tag in ('thin','oversize','sixteen') else 4 if p['n']==50000 else 3)
        order=NAMES.copy()
        random.Random('mix-'+tag).shuffle(order)
        p['order']=order+order[::-1]
        yield tag,p
def fixture(p):
    t=p['tag']
    if t=='sixteen':
        return r"""SET synchronous_commit=on;
CREATE TABLE t(id bigint,tenant_id int,a text,s text,pad text) WITH (autovacuum_enabled=false);
ALTER TABLE t ALTER a SET STORAGE PLAIN,ALTER pad SET STORAGE PLAIN;
SELECT setseed(0.362) \g /dev/null
INSERT INTO t
SELECT i,1+(i-1)%120,
       CASE WHEN i<=2500 THEN 'target'
            WHEN i<=47500 THEN 'group'||((i-2501)/3000)::text
            WHEN i<50000 THEN 'tail'||i::text ELSE repeat('Q',1090) END,
       CASE WHEN i=50000 THEN 'W' ELSE 'N' END,repeat('p',2000)
FROM generate_series(1,50000) g(i) ORDER BY random(),i;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
VACUUM (ANALYZE) t;
SELECT 1 / ((count(*)=50000 AND count(*) FILTER(WHERE a='target')=2500 AND
    count(distinct a)=2516 AND count(*) FILTER(WHERE s='W')=1)::int) AS verified FROM t \gset
"""
    if t in ('thin','oversize'):
        k=1008 if t=='thin' else 2045
        raw=b.prev.fixture()
        needle="WHEN i=10 THEN 'A2'||left(repeat(md5('2'),36),1088)"
        assert raw.count(needle)==1
        raw=raw.replace(needle,f"WHEN i=10 THEN 'A2'||left(repeat(md5('2'),64),{k-2})")
        return raw.replace("min(octet_length(a))=1090","min(octet_length(a))="+str(min(k,1090))).replace("max(octet_length(a))=1090","max(octet_length(a))="+str(max(k,1090)))
    return b.fixture(p)
def cases():
    yield from b.cases(jobs,NAMES,fixture,STEP,'mixbench')
def audit():
    for tag,p,groups in cases():
        for name,rows in groups.items():
            if name=='bytecap':
                assert all(r['a']['mbytes']<=32768 and r['a']['hbytes']<=32768 for r in rows)
            print(tag,name,statistics.median(r['us'] for r in rows),Counter((r['s']['n_distinct'],r['a']['mcv'],r['a']['hist'],r['a']['mcv_index'],r['b']) for r in rows))
        if p['n']<=30000:
            assert [r['a'] for r in groups['mixcap']]==[r['a'] for r in groups['reuse']]
if __name__=='__main__':
    if '--guest' in sys.argv:b.guest(jobs,NAMES,fixture,STEP)
    else:audit()
