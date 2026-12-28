"""New data for two exact resumable searches. Duplicate id and duplicate answer bags."""
import sys
from fractions import Fraction
from collections import Counter
if __package__:
    from . import pager as p
else:
    import pager as p
t,s=p.t,p.s
AUX="""SELECT greatest(2,ceil(least(2*(CASE WHEN s.n_distinct>0 THEN s.n_distinct ELSE -s.n_distinct*h.reltuples END)+3,sqrt(2::float8)*ix.relpages)))::int AS cut
 FROM pg_class ix,pg_class h,pg_stats s
 WHERE ix.oid='t_by_id'::regclass AND h.oid='t'::regclass AND s.schemaname='public'
 AND s.tablename='t' AND s.attname='tenant_id' AND NOT s.inherited"""
DESIGN=[(8,16000,1,80,0.07,77,4),(32,36000,5,1012,0.27,1300,1.1),
        (8,31500,38,456,0.43,25,4),(32,27500,215,1120,0.59,840,4),
        (8,45000,540,160,0.65,3100,1.1),(8,27000,1800,702,0.80,550,4)]
SCHED={'single':('0','1'),'alternate':('-1','1'),'unit':('1','1'),'chunk':('4','8'),'budget':(':cut',':cut')}
OLD={'prior':(':cut',':cut'),'priorunit':('1','1'),'priorhalf':('1','greatest(4,:cut/2)')}
def jobs():
    for j,(b,n,k,w,seed,hit,rpc) in enumerate(DESIGN):
        for hold in (False,True):
            tag=f'n{j+1}-b{b}-k{k}-h{int(hold)}'
            yield tag,dict(tag=tag,block=b,n=n,k=k,w=w,seed=seed,hit=hit,rpc=rpc,hold=hold,reps=2,order=['base'],
                           build=p.BUILD,lib=p.LIB[b],base_build=s.BUILD,base_lib=s.LIB)
def args(cfg):
    f=cfg['hit']
    groups=[('bulk',1,710,f),('med',2,710,17),('medone',2,4*f+18,1),
            ('few',3,710,0),('fewone',3,4*f+118,1),('rare',4,4*f+137,1),
            ('empty',5,801,0),('double',6,802,0),('left',1,-200,0),('right',1,900000,0),
            ('clash',1,803,0),('bothmiss',5,710,0)]
    for name,g,i,n in groups:
        yield name,"rpad('%06d',%d,'r')"%(g,cfg['w']),i,n
    yield 'null','NULL',710,0
def fixture(cfg):
    w,n,k,f=cfg['w'],cfg['n'],cfg['k'],cfg['hit']
    ghost=''
    if cfg['hold']:
        ghost=rf"""BEGIN;
SELECT pg_current_xact_id() AS held_xid \gset
PREPARE TRANSACTION 'bt_hold';
INSERT INTO t SELECT CASE WHEN i<=2800 THEN -i WHEN i<=5600 THEN 802 ELSE 803 END,
 1+i%{k}, rpad(CASE WHEN i<=2800 THEN '000005' WHEN i<=5600 THEN '000006' ELSE '999999' END,{w},'r'),'ghost'
 FROM generate_series(1,8400) i;
DELETE FROM t;
SELECT 1 / ((count(*)=1)::int) AS hold_ok FROM pg_prepared_xacts WHERE gid='bt_hold' AND transaction=:'held_xid'::xid \gset
"""
    # Distinct id namespace for ordinary rows keeps special probes disjoint.
    return rf"""CREATE TABLE t(id bigint NOT NULL,tenant_id int NOT NULL,a text,pad text) WITH (autovacuum_enabled=false);
ALTER TABLE t ALTER COLUMN a SET STORAGE PLAIN,ALTER COLUMN pad SET STORAGE PLAIN;
{ghost}
SELECT setseed({cfg['seed']}) \g /dev/null
INSERT INTO t SELECT CASE WHEN i<={f} OR i BETWEEN {4*f+1} AND {4*f+17} THEN 710
 WHEN i IN ({4*f+18},{4*f+118},{4*f+137}) THEN i ELSE i+100000 END,
 1+(i-1)%{k},
 rpad(lpad((CASE WHEN i<={4*f} THEN 1 WHEN i<={4*f+117} THEN 2 WHEN i<={4*f+136} THEN 3
 WHEN i={4*f+137} THEN 4 ELSE i+100 END)::text,6,'0'),{w},'r'), repeat('p',440)
 FROM generate_series(1,{n}) i ORDER BY random(),i;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t(tenant_id,id);
ALTER TABLE t ALTER COLUMN tenant_id SET STATISTICS 200;
ALTER TABLE t ALTER COLUMN a SET STATISTICS 200;
VACUUM (ANALYZE, INDEX_CLEANUP ON) t;
SELECT 1 / ((count(*)={n} AND count(distinct tenant_id)={k} AND count(*) FILTER(WHERE id=710)={f+17})::int) AS verified FROM t \gset
"""
def render(cfg):
    load=fixture(cfg)+s.install()+p.install(cfg)
    lines,labs=s.test_sql(cfg,SCHED,list(args(cfg)),AUX)
    extra,other=s.test_sql(cfg,OLD,list(args(cfg)),AUX,False)
    return load,p.replace(lines)+extra,labs+other
def cases():
    for tag,x in t.cases('page_transfer',jobs,render):
        assert x['aux_query']==AUX
        c=x['aux']['cut']
        params={a:(int(u.replace(':cut',str(c))),int(v.replace(':cut',str(c)))) for a,(u,v) in SCHED.items()}
        params.update(prior=(c,c),priorunit=(1,1),priorhalf=(1,max(4,c//2)))
        expected={k:n for k,arg,i,n in args(x['params'])}
        for (a,k,rep),doc in zip(x['labels'],x['parts'][0]['plans']):
            if rep==-1 and k!='null' and a in OLD:
                for turn in doc['Plan']['turns']:
                    assert len(turn)==9
                    turn.append(0)
        z,log=p.read(x,expected,params)
        yield tag,x,z,log
def audit():
    xs=list(cases())
    obs=[(tag,k,q) for tag,x,z,logs in xs for k,q in z.items() if k!='null']
    print('differences from direct',sum(q['key']!=q['single'] for _,_,q in obs),sum(q['id']!=q['alternate'] for _,_,q in obs))
    print('sum direct minimum',sum(min(q['single'],q['alternate']) for _,_,q in obs))
    s.summarize(obs,['generic','custom','prior','priorunit','priorhalf','unit','chunk','budget'])
    for a in ('priorunit','unit','chunk','budget'):
        events=[t for tag,x,z,logs in xs for k,q in logs.items() for t in q[a]]
        print(a,Counter(t[9] for t in events),'overshoot',max(t[2]-t[1] for t in events))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render,AUX)
    else:audit()
