"""Observe a SQL-visible statistics snapshot from another connection."""
from pathlib import Path
import sys,json,hashlib,statistics
ROOT=Path(__file__).resolve().parents[1]
NAMES=['base','heapwork','livehint','bounded']
MODES=['cache','snapshot','none']
READ="SELECT seq_scan FROM pg_stat_all_tables WHERE schemaname='public' AND relname='acct';"
CHILD=r'''\! psql -X -qAt -d trial -v ON_ERROR_STOP=1 -c "SET enable_seqscan=on;SET enable_indexscan=off;SET enable_indexonlyscan=off;SET enable_bitmapscan=off;SELECT sum(ver) FROM acct;" >/dev/null'''
QUERY=f"SELECT * FROM acct WHERE code='account-code-with-long-name-{7:040d}' AND ver=6398"
REPS=121
def arguments():
    s=json.loads((ROOT/'summaries/t000273.json').read_bytes())
    return dict(block=s['block'],params=s['params'],versions=NAMES)
def probe(mode):
    return rf"""BEGIN;
SET LOCAL random_page_cost = 1.1;
SET LOCAL stats_fetch_consistency = {mode};
EXPLAIN (COSTS OFF) {QUERY}
\g /dev/null
{CHILD}
{READ}
ROLLBACK;
"""
def bench():
    return "SET stats_fetch_consistency = cache;\nSET random_page_cost=1.1;\n"+(f"\\echo CASE TIME\nEXPLAIN (FORMAT JSON, SUMMARY ON) {QUERY};\n"*REPS)
def guest_run():
    data=Path('guest.py').read_bytes()
    assert hashlib.sha256(data).hexdigest()=='bb8d80f93f5bee7ed770cb19a90b0f8cdc339ef0ac6f15ae780c1f3d81039a58'
    exec(compile(data.decode().split("lock=(HOME/")[0],'guest.py','exec'),globals())
    lock=(HOME/'in-use').open('w')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    try:
        assert block==32 and args['params']['n']+args['params']['updates']==6398
        setup();stop()
        result=dict(args=args,patches={v:build(v) for v in NAMES},tests={m:probe(m) for m in MODES},timing=bench(),runs=[])
        load,_=pieces(args['params'])
        result['setup']=load
        start('base');discard();run(['createdb','trial'])
        sql(load,wait=200)
        sql('CHECKPOINT;')
        stop()
        for v in NAMES+NAMES[::-1]:
            if time.time()>DEAD:raise RuntimeError('deadline')
            start(v)
            assert int(sql("SELECT count(*) FROM pg_prepared_xacts;"))==1
            r=dict(v=v,scans={})
            for mode in MODES:
                before=int(sql(READ))
                seen=int(sql(probe(mode)))
                after=int(sql(READ))
                r['scans'][mode]=[before,seen,after]
                assert after-before==1,r
            plans=[json.loads(t)[0] for t in sql(bench()).split('CASE TIME\n')[1:]]
            r['ms']=[p['Planning Time'] for p in plans]
            r['plan']=plans[-1]['Plan']
            result['runs'].append(r)
            if len(result['runs'])==2*len(NAMES):discard()
            stop()
        print(json.dumps(result))
    finally:stop()
def audit(out):
    sys.path.insert(0,str(ROOT))
    import versions_sweep
    assert out['args']==arguments()
    assert out['setup']==versions_sweep.render(arguments()['params']).split('SET random_page_cost')[0]
    assert out['tests']=={m:probe(m) for m in MODES} and out['timing']==bench()
    assert out['patches']=={v:'9a96fa1fb5bb' if v=='base' else hashlib.sha256((ROOT/(v+'.patch')).read_bytes()).hexdigest() for v in NAMES}
    assert [r['v'] for r in out['runs']]==NAMES+NAMES[::-1]
    for r in out['runs']:
        delays={}
        for m in MODES:
            b,s,a=r['scans'][m]
            assert a-b==1 and s in (b,a)
            delays[m]=a-s
            assert a-s==int(r['v']=='heapwork' and m=='cache')
        assert len(r['ms'])==REPS and min(r['ms'])>=0
        print(r['v'],delays,r['plan'].get('Index Name'),statistics.median(r['ms'][20:]),'ms')
if __name__=='__main__':
    if '--guest' in sys.argv:guest_run()
    else:audit(json.loads((ROOT/'evidence/observe.json').read_bytes()))
