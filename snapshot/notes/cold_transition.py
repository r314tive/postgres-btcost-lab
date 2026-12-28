"""Follow the same relation through a single release of a prepared XID.
Interleaved matched controls retain the horizon. Each probe is a new
connection, so index scan totals are published before counting them.
"""
import json,sys,inspect
from collections import defaultdict
if __package__:from . import cold_repeat as s
else:import cold_repeat as s
t=s.t
NAMES=['base','btmiss']
def jobs():
    for _,q in s.jobs():
        if not q['tag'].endswith('-0-0'):continue
        for j,v in enumerate(NAMES):
            for release in (j,1-j):
                tag=q['source']+'-'+v+'-'+str(release)
                yield tag,dict(tag=tag,source=q['source'],order=[v],release=release,p=q['p'],block=q['block'])
CAT="""SELECT json_build_array(json_build_object('Plan',json_build_object(
   'stats',(SELECT json_object_agg(attname,to_jsonb(s)) FROM pg_stats s
        WHERE schemaname='public' AND tablename='acct' AND NOT inherited),
   'files',(SELECT json_object_agg(relname,
   json_build_array(oid,relfilenode,relpages,reltuples,relallvisible,pg_relation_size(oid)))
   FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind IN ('r','i')))));
"""
def render(q):
    p=q['p']
    setup=s.vs.render(p).split('SET random_page_cost',1)[0].replace("ROLLBACK PREPARED 'bt_hold';","")
    assert "PREPARE TRANSACTION 'bt_hold'"in setup
    lines=[CAT,s.COUNTS];labels=[['catalog',-1,0,''],['stats',-1,0,'']]
    keys=s.arms(dict(q,flip=0))
    for phase in range(3):
        if phase==1:
            lines+=["ROLLBACK PREPARED 'bt_hold';"if q['release']else'BEGIN;ROLLBACK;',s.COUNTS]
            labels.append(['stats',phase,-1,''])
        for j,(arm,k)in enumerate([('u',1),('u',0),('u',0),('u',1),('native',0),('native',1)]):
            kind,key,ver=keys[k]
            lines+=['\n'.join(s.start(arm)+[
              f"SET LOCAL random_page_cost = {p['rpc']};",
              f"SET LOCAL plan_cache_mode = force_{p['mode']}_plan;",
              "PREPARE bt_probe(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;",
              f"{s.vs._EXPLAIN} EXECUTE bt_probe('{key}',{ver});",
              'DEALLOCATE bt_probe;','ROLLBACK;']),s.COUNTS]
            labels+=[[arm,phase,j,kind],['stats',phase,j,kind]]
        lines.append(CAT);labels.append(['catalog',phase,0,''])
    return setup,'\n--SESSION--\n'.join(lines)+'\n',labels
def guest():
    src=inspect.getsource(t.guest)
    old='        raw=sql(probe)'
    assert src.count(old)==1
    src=src.replace(old,"""        raw=''.join(sql(part)for part in probe.split('--SESSION--'))""")
    env=dict(vars(t),STATS=s.STATS)
    exec(src,env);env['guest'](jobs,render)
def cases():
    env=dict(vars(t),STATS=s.STATS)
    exec(inspect.getsource(t.cases),env)
    for tag,x in env['cases']('cold_transition',jobs,render):
        q=x['params'];cat=[];obs=[];cc=[];prev=None
        assert len(x['parts'])==1
        for (arm,phase,j,key),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            z=doc['Plan']
            if arm=='catalog':
                cat.append(z)
            elif arm=='stats':
                assert z['horizon']==1-int(q['release']and phase>=1)
                cc.append(z)
                if key:
                    delta={a:[b-c for b,c in zip(z['idx'][a],prev['idx'][a])]for a in z['idx']}
                    obs[-1].update(u=delta['acct_u'],v=delta['acct_ver'])
                prev=z
            else:
                path,b,n=t.metric(doc)
                assert n==1 and b>0 and (arm!='u'or path=='acct_u')
                obs.append(dict(arm=arm,phase=phase,j=j,key=key,path=path,b=b,
                           cost=z['Total Cost'],ms=doc['Execution Time'],hits=z['Shared Hit Blocks'],reads=z['Shared Read Blocks']))
        yield tag,x,obs,cat,cc
def report(xs):
    for tag,x,obs,cat,cc in xs:
        print(tag,all(c==cat[0]for c in cat),len(set((z['dead'],z['live'])for z in cc)),
           [(r['b'],r['u'][1],r['cost'])for r in obs if r['arm']=='u'and r['key']=='hot'],
           [(r['path'],r['b'])for r in obs if r['arm']=='native'and r['key']=='hot'])
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
