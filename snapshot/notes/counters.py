"""Audit stale statistics and the per-query cost of a physical recheck allowance."""
from pathlib import Path
import json,sys,gzip,hashlib,math
ROOT=Path(__file__).resolve().parents[1]
if '--guest' not in sys.argv:
    sys.path.insert(0,str(ROOT))
    sys.path.insert(0,str(ROOT/'notes'))
import age,append_control,versions_sweep
def jobs():
    refs=[('v019',19),('v021',21),('v041',41),('v054',54),('v273',273),('n078',19),('n100',19),('n500',19)]
    for tag,i in refs:
        s=json.loads((ROOT/'summaries'/f't{i:06d}.json').read_bytes())
        p=dict(s['params'],sample='before',writer='native',reader='cache')
        if tag.startswith('n'):p['n']=int(tag[1:])
        for op in ('update','append'):
            yield f'counter-{tag}-{op}',s['block'],dict(p,op=op)
        if i==273 or tag=='n078':
            for reader in ('none','snapshot','off','reset'):
                yield f'counter-{tag}-{reader}',s['block'],dict(p,op='update',reader=reader)
        if tag in ('n078','v273','v041'):
            for writer in ('native','flush'):
                yield f'counter-{tag}-after-{writer}',s['block'],dict(p,op='update',writer=writer,sample='after')
def next_jobs():
    for tag,b,p in jobs():
        yield tag.replace('counter-','hint-'),b,p
        if p['reader']=='reset':
            yield tag.replace('counter-','hint-')+'-flushed',b,dict(p,reader='flushreset')
    s=json.loads((ROOT/'summaries/t000054.json').read_bytes())
    for mode in ('custom','generic'):
        for key in (6,7):
            yield f'hint-twin-{mode}-{key}',8,dict(s['params'],sample='twin',mode=mode,writer='native',reader='cache',op='twin',fanout=1999,concentrated=True,focus_key=key,verify_rows=True)
def render(p):
    if p['op']=='twin':
        import dispersion
        s=dispersion.distributed(p)
    else:
        s=append_control.render(p) if p['op']=='append' else age.versions(p)
    if p['writer']=='flush':
        # Perform a separate autocommit operation immediately before each ANALYZE.
        s=s.replace('\nANALYZE acct;','\nSELECT pg_stat_force_next_flush();\nANALYZE acct;')
    if p['reader'] in ('reset','flushreset'):
        flush='SELECT pg_stat_force_next_flush();\n' if p['reader']=='flushreset' else ''
        s=s.replace('SET random_page_cost',flush+"SELECT pg_stat_reset_single_table_counters('acct'::regclass);\nSET random_page_cost")
    flag='SET track_counts = off;' if p['reader']=='off' else 'SET stats_fetch_consistency = '+('cache' if p['reader'] in ('reset','flushreset') else p['reader'])+';'
    return s.replace('SET plan_cache_mode',flag+'\nSET plan_cache_mode')
def guest_run():
    import dispersion
    versions_sweep.render=render
    body=Path('guest.py').read_bytes()
    assert hashlib.sha256(body).hexdigest()=='bb8d80f93f5bee7ed770cb19a90b0f8cdc339ef0ac6f15ae780c1f3d81039a58'
    marker='        raw=sql(probe)'
    assert body.decode().count(marker)==1
    # Fresh stats reader in a separate psql before each probe, after restart.
    source=body.decode().replace(marker,'''        record.setdefault("counters",{})[v]=json.loads(sql("""SELECT row_to_json(t) FROM
        (SELECT n_tup_ins,n_tup_upd,n_tup_del,n_tup_hot_upd,n_tup_newpage_upd,
            n_live_tup,n_dead_tup,n_mod_since_analyze,analyze_count,vacuum_count
         FROM pg_stat_all_tables WHERE schemaname='public' AND relname='acct') AS t"""))
'''+marker)
    exec(compile(source,'guest.py','exec'),{'__name__':'__main__'})
def audit(hint=False):
    import protocol
    groups={}
    twin_features=None
    names=['base','bounded','heapwork']+(['livehint'] if hint else [])
    for tag,b,p in (next_jobs() if hint else jobs()):
        f=ROOT/'evidence'/(tag+'.json.gz')
        rec=json.loads(gzip.decompress(f.read_bytes()))
        vs=rec['order']
        assert set(vs)==set(names) and list(rec['plans'])==vs and rec['block']==b and rec['params']==p
        assert rec['patches']=={v:'9a96fa1fb5bb' if v=='base' else hashlib.sha256((ROOT/(v+'.patch')).read_bytes()).hexdigest() for v in vs}
        a,r=render(p).split('SET random_page_cost',1)
        probe='SET random_page_cost'+r.replace("ROLLBACK PREPARED 'bt_hold';","")
        assert (a,probe)==(rec['setup'],rec['probe']) and rec['pin']==1
        z=protocol.score(rec)
        assert all(y['valid'] for q in z.values() for y in q.values())
        assert all(len({tuple(sorted(y['forced'].items())) for y in q.values()})==1 for q in z.values())
        t=rec['physical'][0];h=t['bytes']//(1024*b)
        d=((1024*b-24)//(28+sum(j['avg_width'] for j in rec['stats'])))
        st=rec['counters']['heapwork']
        assert all(rec['counters'][v]==st for v in vs),tag
        visible=h-t['relallvisible']
        dead=min(st['n_dead_tup'],st['n_tup_upd']-st['n_tup_hot_upd'])
        charge=min(visible,math.ceil(dead/d)) if visible>1 and st['n_live_tup']>0 and p['reader'] not in ('snapshot','off') else 0
        diff=rec['plans']['heapwork']['hot_force_u']['Plan']['Total Cost']-rec['plans']['bounded']['hot_force_u']['Plan']['Total Cost']
        assert abs(diff-charge)<0.011,(tag,diff,charge)
        if hint:
            append=(t['relpages']>0 and h>t['relpages'] and st['n_live_tup']>t['reltuples']
                    and st['n_tup_ins']>0 and st['n_mod_since_analyze']>0
                    and st['n_dead_tup']==st['n_tup_upd']==st['n_tup_del']==0)
            ref='base' if append else 'bounded'
            extra=min(visible,math.ceil(dead/d)) if visible>1 and st['n_live_tup']>0 and p['reader']!='off' else 0
            for label in ('hot_force_u','cold_force_u'):
                actual=rec['plans']['livehint'][label]['Plan']['Total Cost']-rec['plans'][ref][label]['Plan']['Total Cost']
                assert abs(actual-extra)<.011,(tag,actual,extra)
            if p['sample']=='twin':
                features=(rec['physical'],rec['stats'],st)
                if twin_features is None:twin_features=features
                assert features==twin_features
                assert z['hot']['livehint']['forced']=={'u':154 if p['focus_key']==7 else 4,'ver':7}
        result=[z['hot'][v]['b'] for v in names]
        print(tag, (st['n_live_tup'],st['n_dead_tup'],st['n_tup_upd'],st['n_tup_hot_upd']), round(diff,2),charge,result,z['hot']['heapwork']['forced'])
        if p['reader']=='cache' and p['sample']=='before':
            groups.setdefault(p['op'],[]).extend(z.values())
    for name,q in groups.items():
        print(name,len(q),'queries, max R',{v:max(z[v]['regret'] for z in q) for v in vs})
if __name__=='__main__':
    if '--guest' in sys.argv:guest_run()
    else:audit('--hint' in sys.argv)
