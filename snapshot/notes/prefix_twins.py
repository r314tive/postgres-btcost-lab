"""Two equal-length new keys in a single table. Probe the common and
singleton key against exactly the same files, statistics and alternatives.
"""
import sys
if __package__:from . import prefix_suite as c
else:import prefix_suite as c
NAMES=['base','project','btgroupam','btmissonly','btmiss']
DESIGN=((8,15864,7,1),(8,15864,7,5),(8,15864,7,17),(8,15864,7,47),
        (32,24951,2,1),(32,24951,2,5),(32,24951,2,17),(32,24951,2,47))
def jobs():
    for idx,(b,n,d,k)in enumerate(DESIGN):
        tag=f'twins-b{b}-k{k}'
        p=dict(family='wide',n=n,distinct=d,seed=.182314,width=985,layout='sorted',
            stats='stale',mode='custom',rpc=4,vacuum=True,extra=True)
        q=c.sample(tag,b,p,'twins',NAMES)
        q['tenants']=k
        yield tag,q
AUX="""SELECT count(*) AS n,count(DISTINCT a) AS ndv,
       count(*) FILTER(WHERE left(a,4)='rare') AS singleton,
       count(*) FILTER(WHERE left(a,4)='mass') AS heavy,
       (SELECT json_build_object('d',n_distinct,'len',cardinality(most_common_freqs),
             'max',most_common_freqs[1],'keys',(SELECT array_agg(left(z,4))FROM
             unnest(most_common_vals::text::text[])z))
        FROM pg_stats WHERE schemaname='public' AND tablename='t' AND attname='a' AND NOT inherited) AS old
       FROM t"""
def render(q):
    p=q['p'];k=q['tenants'];n=p['n'];n0=n//4;d=p['distinct'];w=p['width']
    setup,probe,labels=c.render(q)
    def batch(lo,hi,group):
        return f"""INSERT INTO t
SELECT i,1+(i-1)%{k}, rpad({group},{w},'x'),
       'B'||(i%97)||repeat(md5('b'||(i%97)::text),21),repeat(md5('c'||i::text),21)
FROM generate_series({lo},{hi}) AS keys(i) ORDER BY i;
"""
    setup=setup[:setup.index('SELECT setseed')]+batch(1,n0,f"'old'||(i%{d})::text")+'VACUUM ANALYZE t;\n'
    setup+=batch(n0+1,n,"CASE WHEN i=12345 THEN 'rare' ELSE 'mass' END")
    var=probe[probe.index('SELECT a AS qa'):probe.index('PREPARE sweep_lookup')]
    init=probe[:probe.index('SELECT a AS qa')]+probe[probe.index('CREATE INDEX t_by_id'):probe.index('PREPARE sweep_lookup(text, bigint)')]
    sub=var+probe[probe.index('PREPARE sweep_lookup(text, bigint)'):probe.index('DROP INDEX t_by_id;')]
    select=[[a,i]for a,i in labels if a.startswith('prefix')]
    query=init+sub+sub.replace('12345','12346')+'DROP INDEX t_by_id;\n'
    return setup,query,[['meta','before'],['meta','after']]+select+[['hot_'+a,i]for a,i in select]
def cases():yield from c.cases('prefix_twins',jobs,render,AUX)
def report(xs):
    for tag,x,f,meta in xs:
        print(tag,x['aux'])
        for a in ('prefix','hot_prefix'):
            print(a,[(f[v,a][0]['path'],f[v,a][0]['b'])for v in NAMES],
                  [f['base',a+'_force_'+j][0]['b']for j in ('t_u','t_x','t_a','t_by_id')])
if __name__=='__main__':
    if '--guest'in sys.argv:c.run(jobs,render,AUX)
    else:report(list(cases()))
