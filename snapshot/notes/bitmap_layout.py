"""Fixed marginals, changed overlap. Collect physical row witnesses independent of EXPLAIN."""
from collections import Counter
import sys
if __package__:
    from . import bitmap_control as c,bitmap_data as data
else:
    import bitmap_control as c,bitmap_data as data
t=c.t
AUX="""SELECT json_agg(ARRAY[split_part(substr(ctid::text,2),',',1)::int,
                 rtrim(split_part(ctid::text,',',2),')')::int,tenant_id,left(a,6)::int,id::int]
                 ORDER BY ctid) AS tids FROM t WHERE id<=6 OR left(a,6)::int<=6"""
def jobs():
    for tag,p in data.jobs():yield tag,c.params(p)
def render(p):return data.fixture(p)+c.load_hook(),*c.sql(p,data.keys(p))
def cases():
    for tag,x in t.cases('bitmap_layout',jobs,render):
        assert x['aux_query']==AUX
        yield tag,x,c.summary(x)
def check(xs):
    hits=Counter()
    for tag,x,z in xs:
        p=x['params'];tids=x['aux']['tids']
        assert len(tids)==len({(r[0],r[1]) for r in tids})==5*p['n']+1
        for key,a,i,count in data._arguments(p['n']):
            left=sorted((b,o)for b,o,j,g,h in tids if g==a)
            right=[(b,o)for j,b,o in sorted((j,b,o)for b,o,j,g,h in tids if h==i)]
            joint=set(left)&set(right)
            assert len(joint)==count
            la={b for b,o in left};ri={b for b,o in right};both={b for b,o in joint}
            def runs(rows):return sum(u==0 or rows[u-1][0]!=r[0]for u,r in enumerate(rows))
            for m in c.MEM:
                d={a:z['base',m,key,a]for a in c.ACT}
                for arm,rows,pages in [('a',left,la),('i',right,ri)]:
                    bm=d['b'+arm]
                    cost=bm['ix'][0][0]
                    assert bm['heap']==len(pages)
                    hits[arm,d[arm]['b']-cost-runs(rows)]+=1
                for arm in ('ai','ia'):
                    r=d[arm]
                    assert r['heap']==r['exact']+r['lossy']
                    assert len(both)<=r['heap']<=len(la&ri)
                    if m==16384:assert not r['lossy'] and not r['recheck'] and r['heap']==len(both)
    print('plain residuals',hits)
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render,AUX)
    else:
        xs=list(cases());check(xs);c.audit(xs)
