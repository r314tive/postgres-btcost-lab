"""Work on a single private, disposable PostgreSQL data directory, one case at a time."""
from pathlib import Path
import subprocess as sp, os,sys,shutil,time,json,fcntl,re,gzip,base64,hashlib
from wide_sweep import render as wide
from versions_sweep import render as versions
HOME=Path.home()
os.chdir(HOME)
args=json.loads(sys.stdin.read())
block=args['block']
assert block in [8,32]
H=HOME/f'b{block}'
I=H/'inst'
D=H/'data'
env={**os.environ,'PATH':str(I/'bin')+':'+os.environ['PATH'],'LC_ALL':'C',
     'PGHOST':str(H),'PGPORT':str(49000+block),'PGUSER':'lab','PGDATABASE':'postgres'}
F=H/'src/src/backend/utils/adt/selfuncs.c'
DEAD=1798462620
def run(a, input='',timeout=140,check=True,cwd=H):
    r=sp.run(a,input=input,capture_output=True,text=True,cwd=cwd,env=env,timeout=timeout)
    if check and r.returncode:
        raise RuntimeError([a[0],r.returncode,r.stderr[-1600:],r.stdout[-300:]])
    return r.stdout
def setup():
    if not (D/'PG_VERSION').exists():
        run(['initdb','-D',D,'--no-sync','--locale=C','-E','UTF8','-A','trust'])
        with (D/'postgresql.conf').open('a') as f:
            f.write(f"""
listen_addresses=''
unix_socket_directories='{H}'
port={env['PGPORT']}
shared_buffers='256MB'
max_wal_size='384MB'
checkpoint_timeout='30min'
max_prepared_transactions=2
fsync=off
synchronous_commit=off
autovacuum=off
jit=off
log_min_messages=warning
statement_timeout='100s'
""")
def build(v):
    assert re.fullmatch('[a-z][a-z0-9_]{0,30}',v)
    if v=='base':return '9a96fa1fb5bb'
    patch=(HOME/(v+'.patch')).read_bytes()
    sig=hashlib.sha256(patch).hexdigest()
    marker=H/'bins'/(v+'.stamp')
    if not marker.exists() or marker.read_text()!=sig:
        shutil.copyfile(H/'original.c',F)
        run(['patch','--batch','-p1','--no-backup-if-mismatch'],patch.decode(),cwd=H/'src')
        run(['make','-s','-j4','postgres'],cwd=H/'src/src/backend')
        shutil.copy2(H/'src/src/backend/postgres',H/'bins'/v)
        marker.write_text(sig)
    return sig
def stop():
    if (D/'postmaster.pid').exists():
        run(['pg_ctl','-D',D,'-m','fast','-w','stop'],timeout=60)
def start(v):
    stop()
    shutil.copy2(H/'bins'/v,I/'bin/postgres')
    run(['pg_ctl','-l',H/'runtime.log','-D',D,'-w','start'],timeout=65)
def sql(q,db='trial',wait=140):
    return run(['psql','-X','-qAt','-v','ON_ERROR_STOP=1','-d',db,'-f','-'],q,timeout=wait)
def discard():
    if sql("select 1 from pg_database where datname='trial';","postgres").strip():
        if sql("select 1 from pg_prepared_xacts where gid='bt_hold';","postgres").strip():
            sql("rollback prepared 'bt_hold';")
        run(['dropdb','trial'])
def pieces(p):
    if p['family']=='wide':
        s=wide(p)
        setup_sql=s[s.index("SET random_page_cost"):s.index('SELECT a AS qa')]
        query=s[s.index('SELECT a AS qa'):s.index('DROP TABLE :"lab".t;')]
        common=setup_sql[:setup_sql.index('CREATE TABLE t')]
        return setup_sql,common+query+"DROP INDEX t_by_id;\n"
    if p['family']=='versions':
        s=versions(p)
        a,b=s.split('SET random_page_cost',1)
        return a,'SET random_page_cost'+b.replace("ROLLBACK PREPARED 'bt_hold';","")
    raise ValueError('unknown family')
def measure():
    p=args['params']
    versions=args['versions']
    setup()
    stop()
    if time.time()>DEAD:raise RuntimeError('deadline')
    build_ids={v:build(v) for v in versions}
    load,probe=pieces(p)
    start('base')
    discard()
    run(['createdb','trial'])
    sql(load,wait=200)
    stats=sql("""SELECT json_agg(row_to_json(c)) FROM
    (SELECT relname,relpages,reltuples,relallvisible,pg_relation_size(oid) AS bytes
      FROM pg_class WHERE relnamespace='public'::regnamespace
      AND relkind IN ('r','i') ORDER BY 1) c;""")
    cols=sql("""SELECT json_agg(row_to_json(s)) FROM (SELECT tablename,attname,n_distinct,avg_width,correlation
    FROM pg_stats WHERE schemaname='public' ORDER BY 1,2) s;""")
    counts=sql("select count(*) from pg_prepared_xacts;").strip()
    if p['family']=='versions':assert int(counts)==int(p['horizon']=='held')
    sql('CHECKPOINT;')
    stop()
    record={'block':block,'params':p,'order':versions,'patches':build_ids,'physical':json.loads(stats),'stats':json.loads(cols),
        'pin':int(counts),'plans':{},'setup':load,'probe':probe}
    for v in versions:
        if time.time()>DEAD:raise RuntimeError('deadline')
        start(v)
        if sql("select count(*) from pg_prepared_xacts;").strip()!=counts:raise ValueError("horizon drift")
        raw=sql(probe)
        plans={}
        for chunk in re.split('^CASE ',raw,flags=re.M)[1:]:
            name,val=chunk.split('\n',1)
            plans[name]=json.loads(val)[0]
            assert plans[name]['Plan']['Actual Rows']==1,(name,'row count')
        expected=6 if p['family']=='versions' else 13 if p['extra'] else 10
        assert len(plans)==expected,(len(plans),raw[-100:])
        record['plans'][v]=plans
        if v==versions[-1]:discard()
        stop()
    print(base64.b64encode(gzip.compress(json.dumps(record,separators=(',',':')).encode(),compresslevel=5,mtime=0)).decode())
lock=(HOME/'in-use').open('w')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
try:
    if args.get("task")=="build":
        print(json.dumps({v:build(v) for v in args['versions']}))
    else:measure()
finally:
    stop()
