"""Two indistinguishable front batches with opposite long equal-key tails."""
from fractions import Fraction
import sys
if __package__:
    from . import batch as h
else:
    import batch as h
c,t,pt=h.c,h.t,h.pt
NAMES=['base','bmprove','bmfloor']
def jobs():
    for n in (100000,400000,800000):
        for world in ('L','R'):
            tag=f'n{n}-{world}'
            yield tag,dict(c.params(dict(tag=tag,k=1,block=8,width=8,n=n,m=512,world=world,suite='pair')),order=NAMES if world=='L' else NAMES[::-1])
def fixture(q):
    m=q['m'];n=q['n']
    return rf"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
SET maintenance_work_mem='64MB';
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text) WITH (autovacuum_enabled=false,parallel_workers=0);
INSERT INTO t SELECT i,1,lpad(i::text,8,'0'),'' FROM generate_series(1001,6000) i ORDER BY hashint8(i),i;
ANALYZE t;
INSERT INTO t SELECT CASE WHEN g=1 THEN 2 ELSE 1 END,1,lpad(g::text,8,'0'),''
FROM (SELECT i,CASE WHEN i<={m} THEN 1 WHEN i<={2*m} THEN 2 ELSE {1 if q['world']=='L' else 2} END g
      FROM generate_series(1,{2*m+n}) i) r ORDER BY i;
CREATE INDEX t_a ON t(a) WITH(deduplicate_items=off);
CREATE INDEX t_by_id ON t(tenant_id,id) WITH(deduplicate_items=off);
VACUUM (FREEZE,PARALLEL 0) t;
SELECT 1 / ((count(*)={5000+2*m+n} AND count(*) FILTER(WHERE a='00000001')={m+(n if q['world']=='L'else 0)}
AND count(*) FILTER(WHERE id=1)={m+(n if q['world']=='R'else 0)}
AND count(*) FILTER(WHERE a='00000001'AND id=1)=0)::int) AS verified FROM t \gset
"""
def render(q):
    sql,labels=c.sql(q,{'Q':("'00000001',1",0)},mem=(16384,))
    warm,labels=h.trace(sql,labels)
    head="""SELECT json_build_array(json_build_object('Plan',json_build_object(
        'stats',(SELECT json_agg(row_to_json(s) ORDER BY attname) FROM pg_stats s WHERE tablename='t' AND schemaname='public'),
        'A',(SELECT json_agg(ctid::text ORDER BY ctid) FROM (SELECT ctid FROM t WHERE a='00000001' ORDER BY ctid LIMIT 512) s),
        'I',(SELECT json_agg(ctid::text ORDER BY ctid) FROM (SELECT ctid FROM t WHERE id=1 ORDER BY ctid LIMIT 512) s)
        )));
"""
    return fixture(q)+c.load_hook(),r'\warn at 0'+'\n'+head+r'\warn off'+'\n'+'\n'.join((r'\warn at '+str(1+int(l.split()[-1])))if l.startswith(r'\warn at ') else l for l in warm.splitlines())+'\n',[['metadata']]+labels
def view(x):
    meta=x['parts'][0]['plans'][0]['Plan']
    assert all(part['plans'][0]['Plan']==meta for part in x['parts'])
    assert len(meta['A'])==len(meta['I'])==512
    assert not set(meta['A']) & set(meta['I'])
    y=dict(x,labels=x['labels'][1:],parts=[dict(z,plans=z['plans'][1:],diag=z['diag'][1:]) for z in x['parts']])
    z=h.summary(y)
    h.annotate(z,z)
    return meta,{(v,a):r for (v,m,k,a),r in z.items()}
def physical(x):
    return [{k:v for k,v in row.items()if k!='relfilenode'} for row in x['physical']]
def signature(z):
    # First trace field is the newly allocated index OID.
    return {i:(r['path'],r['cost'],[d[1:]for d in r['trace']],r['plan_b']) for i,r in z.items()}
def metadata(meta):
    return dict(meta,stats=[{k:v for k,v in s.items() if k!='tableid'}for s in meta['stats']])
def cases():
    left={}
    for tag,x in t.cases('batch_pair',jobs,render):
        meta,z=view(x)
        n=x['params']['n']
        if tag.endswith('-L'):
            left[n]=x,meta,z
            continue
        a,head,r=left.pop(n)
        # Path order randomized independently. Query texts and controls fixed.
        assert metadata(meta)==metadata(head) and sorted(x['probe'].splitlines())==sorted(a['probe'].splitlines()) and x['stats']==a['stats']
        if n==400000:
            # Keep as sensitivity analysis. The visibility map differs on reload.
            assert [dict(i,relallvisible=0)for i in physical(a)]==[dict(i,relallvisible=0)for i in physical(x)]
        else:assert physical(a)==physical(x),(tag,physical(a),physical(x))
        assert signature(z)==signature(r),[(i,s,signature(z)[i]) for i,s in signature(r).items()if s!=signature(z)[i]][:3]
        yield n,r,z
def report(xs):
    if __package__:
        from . import batch_bound
    else:
        import batch_bound
    for n,r,z in xs:
        prices=[s['base','native']['prices']for s in (r,z)]
        best=[min(col.values())for col in prices]
        regrets={a:[Fraction(col[a],b)for col,b in zip(prices,best)]for a in c.CTRL}
        print(n,prices,best,'minimax',min((max(row),a) for a,row in regrets.items()))
        batch_bound.solve(*[tuple(row[j]for j in c.CTRL) for row in prices])
        for v in NAMES:
            row=r[v,'native']
            print(v,row['path'],row['plan_b'],row['trace'])
if __name__=='__main__':
    if '--guest'in sys.argv:h.guest(jobs,render)
    else:report(list(cases()))
