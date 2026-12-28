"""Three measured actions for changing skip-scan prefix diversity."""
from pathlib import Path
import gzip,sys,json,hashlib
ROOT=Path(__file__).resolve().parents[1]
if '--guest' not in sys.argv:
    sys.path.insert(0,str(ROOT))
import versions_sweep
original=versions_sweep.render
NAMES=['base','cap','interval','livehint']
def jobs():
    for anchor in (388,391,385,393):
        case=json.loads((ROOT/'summaries'/f't{anchor:06}.json').read_bytes())
        p=case['params']
        levels=[1,2,3,4,8,16]+([32,64,256] if p['n']==2000 else [])
        for k in levels:
            yield f'v{anchor:03}-{k:03}',case['block'],dict(p,tenants=k)
def render(p):
    k=p['tenants']
    assert isinstance(k,int) and 1<=k<=p['n']//2 and p['horizon']=='held'
    a=original(p)
    anchor=f"SELECT 1, '{versions_sweep._PREFIX}'"
    assert anchor in a
    # Change only the first live batch. The last row used for truncation
    # remains tenant 1. Neither queried key ever moves between tenants.
    a=a.replace(anchor,f"SELECT CASE WHEN i IN (7,8) THEN 1 ELSE 1 + i % {k} END, '{versions_sweep._PREFIX}'",1)
    hot=max(1000,p['n'])+p['updates'] if p['updates'] else 7
    seq='\n'.join(versions_sweep._measurements(hot,'')).replace('BEGIN;',"""BEGIN;
SET LOCAL enable_indexscan = off;
SET LOCAL enable_indexonlyscan = off;
SET LOCAL enable_bitmapscan = off;""").replace('CASE hot','CASE hot_force_seq').replace('CASE cold','CASE cold_force_seq')
    release="ROLLBACK PREPARED 'bt_hold';"
    assert a.count(release)==1
    return a.replace(release,seq+'\n'+release)
PROOF="""SELECT json_build_array(count(*),count(DISTINCT tenant),min(tenant),max(tenant),
count(*) FILTER(WHERE tenant=1 AND code IN ('account-code-with-long-name-0000000000000000000000000000000000000007','account-code-with-long-name-0000000000000000000000000000000000000008'))) FROM acct;"""
def guest_run():
    versions_sweep.render=render
    body=Path('guest.py').read_bytes()
    assert hashlib.sha256(body).hexdigest()=='bb8d80f93f5bee7ed770cb19a90b0f8cdc339ef0ac6f15ae780c1f3d81039a58'
    source=body.decode()
    def change(a,b):
        nonlocal source
        assert source.count(a)==1
        source=source.replace(a,b)
    change("    sql('CHECKPOINT;')","    proof=json.loads(sql("+repr(PROOF)+"))\n    sql('CHECKPOINT;')")
    change("'pin':int(counts)","'proof':proof,'pin':int(counts)")
    change("expected=6 if","expected=8 if")
    change('        raw=sql(probe)','''        record.setdefault("counters",{})[v]=json.loads(sql("""SELECT row_to_json(t) FROM
        (SELECT n_tup_ins,n_tup_upd,n_tup_del,n_tup_hot_upd,n_tup_newpage_upd,
            n_live_tup,n_dead_tup,n_mod_since_analyze,analyze_count,vacuum_count
         FROM pg_stat_all_tables WHERE schemaname='public' AND relname='acct') AS t"""))
        raw=sql(probe)''')
    exec(compile(source,'guest.py','exec'),{'__name__':'__main__'})
def score(rec):
    import protocol
    z={}
    p=rec['params']
    assert rec['proof']==[p['n'],p['tenants'],1,p['tenants'],2],rec['proof']
    for v,plans in rec['plans'].items():
        assert len(plans)==8
        for label in ('hot','cold'):
            natural=protocol.measure(plans[label])
            forced={i:protocol.measure(plans[label+'_force_'+i]) for i in ('u','ver','seq')}
            b={i:x['b'] for i,x in forced.items()}
            paths={'acct_u':'u','acct_ver':'ver','Seq Scan':'seq'}
            assert all(paths.get(x['path'])==i for i,x in forced.items())
            nodes=[n for n in protocol.walk(plans[label+'_force_ver']['Plan']) if n.get('Index Name')=='acct_ver']
            assert len(nodes)==1
            path=paths.get(natural['path'],'other')
            z.setdefault(label,{})[v]=dict(path=path,b=natural['b'],forced=b,regret=natural['b']/min(natural['b'],*b.values()),
                costs={i:x['cost'] for i,x in forced.items()},searches=nodes[0].get('Index Searches'),
                match=natural['b']==b.get(path))
    return z
def load(prefix,tag):
    return json.loads(gzip.decompress((ROOT/'evidence'/(prefix+tag+'.json.gz')).read_bytes()))
def cases(versions=NAMES,prefix='tenant-',gen=jobs,renderer=render):
    for tag,b,p in gen():
        rec=load(prefix,tag)
        vs=rec['order']
        assert set(vs)==set(versions) and list(rec['plans'])==vs and rec['params']==p and rec['block']==b
        assert rec['patches']=={v:'9a96fa1fb5bb' if v=='base' else hashlib.sha256((ROOT/(v+'.patch')).read_bytes()).hexdigest() for v in vs}
        a,r=renderer(p).split('SET random_page_cost',1)
        assert (a,'SET random_page_cost'+r.replace("ROLLBACK PREPARED 'bt_hold';",""))==(rec['setup'],rec['probe'])
        assert rec['pin']==1 and len({json.dumps(x,sort_keys=True) for x in rec['counters'].values()})==1
        yield tag,rec,score(rec)
def audit(versions=NAMES,prefix='tenant-',gen=jobs,renderer=render):
    rows=[]
    for tag,rec,z in cases(versions,prefix,gen,renderer):
        rows.append((tag,z))
        h=z['hot']['cap']
        c=z['cold']['cap']
        print(tag,*[q['forced'][i] for q in (h,c) for i in ('u','ver')],h['forced']['seq'],h['searches'],c['searches'],*h['costs'].values(),
              *['/'.join(z[k][v]['path'] for k in ('hot','cold')) for v in versions])
    for v in versions:
        tests=[(z[k][v]['regret'],z[k][v]['b']/z[k]['base']['b'],tag,k) for tag,z in rows for k in z]
        print(v,len(tests),'max R',max(tests),'max to base',max(x[1] for x in tests),'improved/same/worse',[sum((x[1]>1)-(x[1]<1)==k for x in tests) for k in (-1,0,1)])
    unmatched=[(tag,k) for tag,z in rows for k,q in z.items() if not all(x['match'] for x in q.values()) or len({tuple(x['forced'].items()) for x in q.values()})!=1]
    print('unmatched',unmatched)
if __name__=='__main__':
    if '--guest' in sys.argv:guest_run()
    else:audit()
