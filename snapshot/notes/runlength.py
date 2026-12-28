"""Direct page-position assertions plus per-relation buffer accounting."""
import sys,json,hashlib
from pathlib import Path
if __package__:
    from . import spreadtenant,tenant
else:
    import spreadtenant,tenant
FANOUT=(1,2,16,69,70,71,128,512,1999)
def jobs():
    s=json.loads((tenant.ROOT/'summaries/t000388.json').read_bytes())
    for f in FANOUT:
        yield dict(block=8,params=dict(s['params'],tenants=8,fanout=f),versions=['base'])
def make(p):
    prior=spreadtenant.FANOUT
    try:
        spreadtenant.FANOUT=FANOUT
        template=spreadtenant.render(p)
    finally:
        spreadtenant.FANOUT=prior
    pre=template.split('SET random_page_cost',1)[0]
    change=spreadtenant.replace_once
    pre=change(pre,'DO $$\nDECLARE',r"""SELECT 1 / ((count(*)=2000 AND bool_and(ctid = format('(%s,%s)', (ver-1)/70, (ver-1)%70+1)::tid))::int)
 AS original_checked FROM acct \gset
DO $$
DECLARE
    assigned tid;""")
    pre=change(pre,'AND ver = previous_ver;','AND ver = previous_ver RETURNING ctid INTO assigned;')
    pre=change(pre,'        COMMIT;',"""        IF assigned IS DISTINCT FROM format('(%s,%s)', (1999+i)/70, (1999+i)%70+1)::tid THEN
            RAISE EXCEPTION 'unexpected ctid at %, got %', i, assigned;
        END IF;
        COMMIT;""")
    c=r"""SELECT json_build_array(
(SELECT heap_blks_read+heap_blks_hit FROM pg_statio_user_tables WHERE relname='acct'),
(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_user_indexes WHERE indexrelname='acct_u'),
(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_user_indexes WHERE indexrelname='acct_ver'),
(SELECT n_tup_newpage_upd FROM pg_stat_user_tables WHERE relname='acct'));"""
    probe="SET random_page_cost=1.1;\nSET enable_bitmapscan=off;\nSET enable_seqscan=off;\nSET stats_fetch_consistency=none;\n"
    hot=2001+p['fanout']*(11959//p['fanout'])
    for k,ver in [(7,hot),(8,8)]:
        q=f"EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) SELECT * FROM acct WHERE code='account-code-with-long-name-{k:040d}' AND ver={ver}"
        probe+=rf"""{q}
\g /dev/null
SELECT pg_stat_force_next_flush();
\echo CASE pre{k}
{c}
\echo CASE plan{k}
{q};
SELECT pg_stat_force_next_flush();
\echo CASE post{k}
{c}
"""
    return pre,probe
def guest_run():
    body=Path('guest.py').read_bytes()
    assert hashlib.sha256(body).hexdigest()=='bb8d80f93f5bee7ed770cb19a90b0f8cdc339ef0ac6f15ae780c1f3d81039a58'
    exec(compile(body.decode().split("lock=(HOME/")[0],'guest.py','exec'),globals())
    lock=(HOME/'in-use').open('w')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    try:
        assert block in (8,32) and args['versions']==['base']
        if time.time()>DEAD:raise RuntimeError('deadline')
        setup();stop()
        result=dict(args=args,revision=build('base'))
        load,probe=make(args['params'])
        result.update(setup=load,probe=probe)
        start('base');discard();run(['createdb','trial'])
        sql(load,wait=200)
        assert int(sql("SELECT count(*) FROM pg_prepared_xacts;"))==1
        sql('CHECKPOINT;')
        stop();start('base')
        raw=sql(probe)
        result['observation']={}
        for chunk in re.split('^CASE ',raw,flags=re.M)[1:]:
            name,val=chunk.split('\n',1)
            result['observation'][name]=json.loads(val)
        discard();stop()
        print(json.dumps(result))
    finally:stop()
def transitions(f):
    return 170*min(f,70)+2*min(f,30)
def runs(f):
    return len({0}|{(1999+i)//70 for i in range(1,11961,f)})
def audit(rec,job,strict=True):
    assert rec['args']==job and rec['revision']=='9a96fa1fb5bb'
    p=job['params']
    assert make(p)==(rec['setup'],rec['probe'])
    f=p['fanout']
    obs=rec['observation']
    assert len(obs)==6
    row=[]
    for k in ('7','8'):
        plan=obs['plan'+k][0]['Plan']
        assert plan['Node Type']=='Index Scan' and plan['Index Name']=='acct_u' and plan['Actual Rows']==1
        total=plan['Shared Hit Blocks']+plan['Shared Read Blocks']
        a,b=obs['pre'+k],obs['post'+k]
        heap,index,other=[y-x for x,y in zip(a[:3],b[:3])]
        expected=runs(f) if k=='7' else 1
        if strict:
            assert a[3]==b[3]==transitions(f)
            assert other==0 and total==heap+index and heap==expected,(f,k,heap,index,other,total,expected)
        row.append((total,heap,index,other,expected))
    print(f,a[3],transitions(f),*row)
def verify():
    for job in jobs():
        f=job['params']['fanout']
        rec=json.loads((tenant.ROOT/'evidence'/f'runs-{f:04d}.json').read_bytes())
        audit(rec,job)
if __name__=='__main__':
    if '--guest' in sys.argv: guest_run()
    else:verify()
