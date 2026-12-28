"""Steady vs switching strategy. Both indexes remain, one open connection per episode."""
import json,inspect,sys
from pathlib import Path
from statistics import median
if __package__:
    from . import cold_cost as cc,horizon_pq as pq
else:import cold_cost as cc,horizon_pq as pq
c=cc.c;s=c.s;t=c.t
NAMES=['base','project','btmiss']
CLIENT={'source':'7e1c5baa31d241cdd31223ba6e62f72ef8f928983124ead83cacf2ee914c0f73',
'8':['06986eefb152c35bc7e6b9509be073f9e5312a883b8b1ed36f68895c1cbf4a45','3f9dcd596613b41bacadb7f507f3f844f3fd3d36e8628f835658bbd1a5f2989d']}
STRAT=['M','I','IM','V','P','B']
def jobs():
    orig=dict(c.jobs())['t002654-base-0']
    for i in range(18):
        # Balance each position and each immediately preceding label in blocks of six.
        for j,k in enumerate([0,1,5,2,4,3]):
            mode=STRAT[(k+i)%6]
            tag=f'r{i:02}-{mode}'
            ver={'B':'btmiss','P':'project'}.get(mode,'base')
            yield tag,dict(orig,tag=tag,mode=mode,release=int((i%6)//2!=(i//6+1)%3),row=i,pos=j,order=[ver],
                           size=21,client=CLIENT['8'])
SQL='SELECT * FROM acct WHERE code=$1 AND ver=$2'
VSQL='SELECT * FROM (SELECT * FROM acct WHERE ver=$2 OFFSET 0) v WHERE code=$1'
WSQL='SELECT * FROM (SELECT * FROM acct WHERE code=$1 OFFSET 0) u WHERE ver=$2'
def render(q):
    setup=c.render(q)[0]
    _,key,ver=s.arms(dict(q,flip=0))[0]
    lines=['SET random_page_cost = 1.1;','SET plan_cache_mode = force_generic_plan;',
           'SET enable_seqscan = off; SET enable_indexscan = off; SET enable_indexonlyscan = off;']
    labels=[['start',0]]
    def cmd(stmt,kind,j):
        lines.append(stmt);labels.append([kind,j])
    cmd('!w'+WSQL,'prepw',0)
    for j in range(7):
        if j==4 and q['release']:lines.append("ROLLBACK PREPARED 'bt_hold';")
        cmd(f'?w{key}|{ver}|1','warm',j)
    lines.append('RESET enable_seqscan; RESET enable_indexscan; RESET enable_indexonlyscan;')
    mode=q['mode']
    if mode in ('I','IM'):cmd('@SET enable_bitmapscan=off;','off',0)
    cmd('!a'+(VSQL if mode=='V'else SQL),'prep',0)
    stmt='a'
    for j in range(q['size']):
        if j==1 and mode=='IM':
            cmd('@RESET enable_bitmapscan;','on',j)
            cmd('!b'+SQL,'prep',j)
            stmt='b'
        cmd(f'?{stmt}{key}|{ver}|1','call',j)
    if mode=='I':cmd('@RESET enable_bitmapscan;','restore',q['size'])
    cmd(""">SELECT json_build_array(json_build_object('Plan',json_object_agg(name,json_build_array(custom_plans,generic_plans)))) FROM pg_prepared_statements;""",'clock',0)
    for k in ('ab' if stmt=='b'else'a')+'w':
        cmd(f">{s.vs._EXPLAIN} EXECUTE {k}('{key}',{ver});",'plan',k)
    labels.append(['end',0])
    return setup,'\n'.join(lines)+'\n',labels
def guest():
    env=dict(vars(cc),jobs=jobs,render=render)
    exec(inspect.getsource(cc.guest).replace("H/'cold-pq'","H/'horizon-pq'"),env)
    env['guest']()
def cases():
    assert CLIENT==json.loads(Path(__file__).with_name('horizon_pq.json').read_bytes()) and pq.fingerprint()==CLIENT['source']
    env=dict(vars(t),STATS=s.STATS)
    exec(inspect.getsource(t.cases),env)
    for tag,x in env['cases']('horizon_live',jobs,render):
        q=x['params'];mode=q['mode'];calls=[];seq=[];ctrl={};plans={}
        assert x['counters_query']==s.COUNTS
        total=0
        for (k,i),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
            z=doc['Plan']
            if k=='start':first=z
            elif k=='end':last=z
            elif k=='clock':
                assert z==({'w':[0,7],'a':[0,1],'b':[0,20]}if mode=='IM'else{'w':[0,7],'a':[0,21]}),z
            elif k=='plan':
                path,b,n=t.metric(doc)
                assert n==1 and b>0
                plans[i]=path,z['Node Type'],b
            else:
                us=z['ns']/1000
                assert us>0
                if k in ('call','warm'):assert z['n']==1
                if k in ('prepw','warm'):continue
                total+=us
                if k=='call':
                    assert i==len(calls)
                    calls.append(us);seq.append(total)
                else:ctrl[(k,i)]=us
        assert first['horizon']==1 and last['horizon']==1-q['release']
        assert len(seq)==q['size']
        yield tag,x,calls,seq,ctrl,plans,first,last
def report(xs):
    for tag,x,rr,seq,ctrl,p,start,end in xs:
        print(tag,p,end['idx'],round(sum(rr)),round(seq[-1]))
if __name__=='__main__':
    if '--guest'in sys.argv:guest()
    else:report(list(cases()))
