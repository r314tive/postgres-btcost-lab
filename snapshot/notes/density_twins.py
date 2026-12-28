"""Matched physical separator keys. Move hidden groups without changing any page endpoints."""
import sys
if __package__:from . import density_scan as d
else:import density_scan as d
v=d.v
c=d.c
s=d.s
t=d.t
NAMES=d.NAMES
SIZES=[12,35,83,147,293,648,1751,3677]
def jobs0():
    for b,L,h,m,w in [(8,261,33,32,144),(32,1051,31,28,196)]:
        for layout in ['none','all','early','middle','late','packed']:
            tag=f'twins-b{b}-h{h}-m{m}-{layout}'
            q=dict(tag=tag,k=19,initial=76,n=(h+m)*L,width=w,block=b,layout=layout,
                   arms=v.p.ARM,sizes=SIZES,hook=c.LIB,hook_build=c.BUILD,L=L,h=h,m=m)
            yield tag,v.params(q,'twin')
def jobs():
    for tag,q in jobs0():yield tag,d.params(q)
def fixture(q):
    n,w,L,h,m=(q[k]for k in ('n','width','L','h','m'))
    chunks=['WHEN i<=8 THEN i'];off=8
    for j,cnt in enumerate(q['sizes'],1):
        off+=cnt-1;chunks.append(f'WHEN i<={off} THEN {j}')
    layout=q['layout']
    test={'none':'false','all':'true','early':'j=0','middle':f'j={m//2}','late':f'j={m-1}','packed':'true'}[layout]
    expr=f'greatest(0,r-({L}-9))'if layout=='packed'else f'(8*r)/({L}-1)'
    shape=(1+m+7*({'none':0,'all':m,'packed':m}.get(layout,1)))
    load=s.init(q)+rf"""DELETE FROM t;
VACUUM (PARALLEL 0) t;
WITH stream AS (SELECT i, (i-1)/{L}-{h} AS j,(i-1)%{L} AS r,
  CASE {' '.join(chunks)} ELSE 900 END AS akey
  FROM generate_series(1,{n}) i)
INSERT INTO t SELECT 3100000019::bigint+43*i,
   CASE WHEN j<0 THEN 1 ELSE 1+8*j+CASE WHEN {test} THEN {expr} WHEN r={L-1} THEN 8 ELSE 0 END END,
   rpad('s'||lpad(akey::text,7,'0'),{w},'x'),repeat('z',140)
FROM stream ORDER BY hashint4(i+147),i;
REINDEX TABLE t;
VACUUM (PARALLEL 0) t;
ANALYZE t(a,id);
SELECT 1 / ((count(*)={n} AND count(DISTINCT id)={n}
    AND count(DISTINCT tenant_id)={shape})::int) AS shape_ok FROM t \gset
SELECT 1 / ((n_distinct=-0.25 AND cardinality(most_common_freqs)={q['k']})::int)
    AS prior_ok FROM pg_stats WHERE tablename='t' AND attname='tenant_id' AND NOT inherited \gset
"""
    return load+v.fixture(dict(q,layout='grow')).split('AS prior_ok FROM pg_stats',1)[1].split(r'\gset',1)[1].lstrip('\r\n')
def render(q):return d.render1(q,fixture(q))
def cases():
    reg={}
    for tag,x in t.cases('density_twins',jobs,render):
        q=x['params']
        data=x['aux']['leaves']
        assert all(row[4]==q['L']for row in data)
        signature=([r[:5]for r in data],x['stats'],[{k:v for k,v in row.items()if k!='relfilenode'}for row in x['physical']])
        assert signature==reg.setdefault(q['block'],signature)
        yield tag,x,d.observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:d.report(list(cases()))
