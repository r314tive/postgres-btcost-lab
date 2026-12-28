"""ANALYZE using the twoval binary, then plan the same database with stock and center."""
import sys,hashlib
if __package__:
    from . import skew
else:
    import skew
NAMES=['base','center']
PREFIX='twoval-'
original=skew.render
def jobs():
    for b,n,k,seed in [(8,15000,128,.442),(32,15521,120,.219),(8,15521,120,.219)]:
        for mode in ('custom','generic'):
            w=1090 if n==15000 else 1021
            p=dict(family='skew',n=n,rare=1,tenants=k,width=w,seed=seed,mode=mode,rpc=4,slot='raw')
            yield f'b{b}-w{w}-{mode[0]}-k{k}-r1-raw',b,p
    for target,third,nrep in ((100,True,10),(109,False,2),(110,False,2)):
        for rep in range(nrep):
            p=dict(family='skew',n=50000,rare=25000,tenants=120,width=1090,seed=.362,
                   mode='custom',rpc=4,shadow=True,third=third,target=target,rep=rep)
            yield f'shadow-{target}-{rep:02d}',32,p
def render(p):
    load,probe=original(p)
    load='SET synchronous_commit = on;\n'+load
    if p.get('shadow'):
        assert p['target'] in (100,109,110)
        load=load.replace('b text,c text)','b text,c text,s text GENERATED ALWAYS AS (left(a,2)) STORED)')
        load=load.replace('VACUUM (ANALYZE) t;',f"ALTER TABLE t ALTER COLUMN b SET STATISTICS {p['target']};\nVACUUM (ANALYZE) t;")
        if p['third']:
            load=load.replace("CASE WHEN i<=25000 THEN 'A0'","CASE WHEN i=10 THEN 'A2'||left(repeat(md5('2'),36),1088) WHEN i<=25000 THEN 'A0'")
            load=load.replace("count(distinct a)=2","count(distinct a)=3")
        load+=r"SELECT 1 / (bool_and(s=left(a,2))::int) AS shadow_ok FROM t \gset"+'\n'
    return load,probe
def audit():
    if __package__:from . import rank
    else:import rank
    ctrl={tag:(x,z) for tag,x,z in skew.cases(rank.NAMES,rank.PREFIX,rank.jobs,rank.render)}
    for tag,x,z in skew.cases(NAMES,PREFIX,jobs,render):
        meta=x['analyzer']
        log=(skew.ROOT/'checks'/('twoval-8-PASS.txt' if x['block']==8 else 'twoval-32-FAIL.txt')).read_bytes()
        assert meta['version']=='twoval' and meta['patch']==hashlib.sha256((skew.ROOT/'twoval.patch').read_bytes()).hexdigest()
        assert meta['patch'].encode() in log and meta['sha256'].encode() in log
        s={u['attname']:u for u in x['stats']}
        if tag.startswith('shadow'):
            eligible=s['s']['n_distinct']==2 and x['params']['target']<110
            if eligible:
                assert all(s['a'][j]==s['s'][j] for j in ('n_distinct','null_frac','most_common_freqs','correlation'))
            else:
                assert s['a']['n_distinct']==-1 and s['a']['most_common_freqs'] is None and s['a']['correlation'] is None
            print(tag,'short',s['s']['n_distinct'],'wide',s['a']['n_distinct'],'prefix',[(v,z['prefix_common'][v]['path'],z['prefix_common'][v]['b']) for v in NAMES])
        else:
            y,w=ctrl[tag[:-3]+'mcv']
            assert x['stats']==y['stats'] and x['physical']==y['physical'] and x['probe']==y['probe']
            assert all((q[v]['b'],q[v]['path'])==(w[k][v]['b'],w[k][v]['path']) for k,q in z.items() for v in NAMES)
            print(tag,'matches restored statistics and 12 automatic decisions')
if __name__=='__main__':
    if '--guest' in sys.argv:
        skew.render=render
        skew.guest_run(analyzer='twoval')
    else:audit()
