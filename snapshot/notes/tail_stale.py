"""Index-prefix tests for additional data after ANALYZE. Two real forced plain scan controls."""
import sys
if __package__:from . import tail_test as c
else:import tail_test as c
h=c.h
m=c.m
t=c.t
PLUGIN={'source':'6997095645fe11962b46e02fad21384e2d81bfd9ed41be7bf1823bdba6b6758f',
        '8':'e0cf9fa2a30362cb849650d823714b7a5938bd8751e16300130bd2ec49328b6a',
        '32':'9b9e0b1ed3c1dc6b2a82338ed666db56be87ead76545edffcd520fcf08db7559'}
NAMES=['base']
ARMS=['auto','a','i','packed','fixed','scaled']
ROUTE={'a':1,'i':2,'packed':26,'fixed':28,'scaled':29}
SEQ={'cold_flip':'XYUXY','warm_flip':'XYUXY','cold_even':'UPZUN','warm_even':'UPZUN','cold_edge':'ECHUC','warm_edge':'ECHUC'}
def params(tag,b,k,w,n,large,small,both,pattern,suite='stale',seq=SEQ,reps=5,arms=ARMS):
    q=dict(tag=tag,block=b,k=k,width=w,initial=n,large=large,small=small,both=both,pattern=pattern,suite=suite)
    rows=n+sum(l+r-z for l,r,z in groups(q).values())
    return dict(c.params(dict(q,n=rows,rows=rows),seq,reps,arms),hook=PLUGIN[str(b)])
def jobs():
    for b,k,w in [(32,1,400),(8,31,168),(8,182,104)]:
        tag=f'stale-b{b}-k{k}-w{w}'
        yield tag,params(tag,b,k,w,18000,4500,27,410,'mix')
def groups(q):
    l,s,r=q['large'],q['small'],q['both']
    return {'X':(l,1,1),'Y':(1,l,1),'U':(1,1,1),'P':(r,r,1),'Z':(0,0,0),
            'N':(1,0,0),'E':(s,1,1),'C':(s,0,0),'H':(s,s,1)}
def bind(q,i):return f"rpad('s{i:07d}',{q['width']},'x'),{3100000019+43*i}"
def args(q):return {k:(bind(q,j),z)for j,(k,(a,b,z))in enumerate(groups(q).items(),1)}
def init(q):
    b,w,k,n=(q[f]for f in ('block','width','k','initial'))
    return f"""SET max_parallel_workers_per_gather=0;
SET max_parallel_maintenance_workers=0;
CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text)
  WITH(autovacuum_enabled=false,parallel_workers=0);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN, ALTER COLUMN pad SET STORAGE PLAIN;
INSERT INTO t SELECT 3100000019::bigint+43*(i+1000),1+(i-1)%{k},
    rpad('s'||lpad((1000+i)::text,7,'0'),{w},'x'),repeat('y',140)
    FROM generate_series(1,{n}) i ORDER BY hashint4(i+135),i;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
ALTER TABLE t ALTER COLUMN a SET STATISTICS 350,ALTER COLUMN id SET STATISTICS 350,
              ALTER COLUMN tenant_id SET STATISTICS 350;
VACUUM (ANALYZE,PARALLEL 0) t;
"""
def append(q):
    values=','.join(f'({j},{a},{b},{z})'for j,(a,b,z)in enumerate(groups(q).values(),1))
    w,k=q['width'],q['k']
    order={'mix':'hashint4(j*391817+i),j,i','cluster':'j,i','stripe':'i%19,j DESC,i'}[q['pattern']]
    return f"""WITH bins(j,na,ni,nz) AS (VALUES {values}), stream AS (
   SELECT j,i,CASE WHEN i<=na THEN j ELSE 1000000+100000*j+i END AS aa,
          CASE WHEN i<=nz OR i>na THEN j ELSE 2000000+100000*j+i END AS ii
   FROM bins CROSS JOIN LATERAL generate_series(1,na+ni-nz) i)
INSERT INTO t SELECT 3100000019::bigint+43*ii,1+(i+j-1)%{k},
    rpad('s'||lpad(aa::text,7,'0'),{w},'x'),repeat('z',140)
    FROM stream ORDER BY {order};
"""
def fixture(q):
    checks=[f"count(*)={q['n']}"]
    for j,(a,b,z)in enumerate(groups(q).values(),1):
        col,id=bind(q,j).rsplit(',',1)
        checks+=[f"count(*) FILTER(WHERE a={col})={a}",f"count(*) FILTER(WHERE id={id})={b}",
                 f"count(*) FILTER(WHERE a={col} AND id={id})={z}"]
    return init(q)+append(q)+rf"""VACUUM (PARALLEL 0) t;
SELECT 1 / (({' AND '.join(checks)})::int) AS shape_ok FROM t \gset
SELECT 1 / ((count(*)=2 AND bool_and(n_distinct=-1 AND most_common_freqs IS NULL))::int)
 AS old_ok FROM pg_stats WHERE schemaname='public' AND tablename='t' AND attname IN ('id','a') \gset
"""
def control(a,j):return ('force_generic_plan',ROUTE[a])if a in ROUTE else h.setting(a,j)
def edit(s):return c.edit(s).replace('bt_tail_plugin','bt_tail_guard')
def render(q):
    sql,probe,labels=h.batch(q,fixture(q),args(q),control)
    return edit(sql),edit(probe),labels
def verify(q,p,k):
    a,b,_=groups(q)[k]
    initial=p['Before'];i=p['First TIDs'];j=p['Second TIDs'];cap=p['Cap']
    assert initial in (1,2)
    if cap:
        assert i==min((a,b)[initial-1],cap),(p,k,a,b)
        assert j==(min((a,b)[2-initial],17)if i==cap else -1)
        assert p['Selected']==(3-initial if 0<=j<17 else initial)
        assert p['Probe blocks']>0
    else:assert i==j==-1 and p['Probe blocks']==0
    return dict(pre=initial,first=i,second=j,cap=cap,bp=p['Probe blocks'])
def observe(x):
    before=m.setting
    try:
        m.setting=control
        z=m.observe(x)
    finally:m.setting=before
    for (name,a,i,j,k,n),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
        u=z[name,a,i][j];p=doc['Plan']
        if a in ('a','i'):assert u['path']==a
        if not u['mux']:continue
        assert u['inputs']==(1,1,x['params']['k'])
        assert p['Cap']=={'packed':0,'fixed':17,'scaled':17+8*(x['params']['k']-1)}[a]
        u.update(verify(x['params'],p,k))
    return z
def cases():
    for tag,x in t.cases('tail_stale',jobs,render):yield tag,x,observe(x)
def report(xs,arms=ARMS):
    rows=list(h.episodes(xs))
    for k in list(xs[0][1]['params']['seq'])+['all']:
        print('time',k,[(a,round(sum(h.price(d[a])for _,name,d in rows if k=='all'or name==k),1))for a in arms])
    for tag,x,z in xs:
        for a in ('packed','fixed','scaled'):
            print(tag,a,[(u['k'],u['path'],u['bp'],u['root_b'],u['pe'])for key in ('warm_flip','warm_edge') for u in z[key,a,0][:3]])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
