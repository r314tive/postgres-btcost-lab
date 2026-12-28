"""Literal and statistics aliasing via order-preserving shifts of new labels."""
import sys
if __package__:from . import prefix_twins as twin
else:import prefix_twins as twin
c=twin.c
NAMES=['base','btgroupam','btmissonly','btmiss']
def jobs():
    for b,n,d,ks in [(8,15864,7,[1,47,78,111]),(32,24951,2,[1,17,32,47])]:
        for k in ks:
            for hot in (0,1):
                tag=f'alias-b{b}-k{k}-g{hot}'
                p=dict(family='wide',n=n,distinct=d,seed=.182314,width=985,layout='sorted',
                    stats='stale',mode='custom',rpc=4,vacuum=True,extra=True)
                q=c.sample(tag,b,p,'alias',NAMES)
                q.update(tenants=k,hot=hot)
                yield tag,q
AUX="""SELECT count(*) AS n,count(DISTINCT a) AS ndv,
       count(*) FILTER(WHERE id=12345) AS id_rows,
       count(*) FILTER(WHERE a=rpad('qqqq',985,'x')) AS candidates,
       count(*) FILTER(WHERE a=rpad('qqqq',985,'x')AND id=12345) AS answer,
       (SELECT json_object_agg(attname,to_jsonb(s)) FROM pg_stats s
        WHERE schemaname='public' AND tablename='t' AND NOT inherited) AS stats_all,
       (SELECT json_build_array(datcollate,datctype)FROM pg_database WHERE datname=current_database()) AS locale
       FROM t"""
def render(q):
    p=q['p'];k=q['tenants'];n=p['n']
    setup,probe,labels=twin.render(q)
    other='rrrr' if q['hot'] else 'qqqq'
    main='qqqq' if q['hot'] else 'pppp'
    setup=setup.replace("i=12345 THEN 'rare' ELSE 'mass'",f"i={n} THEN '{other}' ELSE '{main}'")
    setup=setup.replace(f'SELECT i,1+(i-1)%{k}, rpad(CASE',f'SELECT CASE WHEN i={n} THEN 12345 ELSE i END,1+(i-1)%{k}, rpad(CASE')
    sub=probe[:probe.index('SELECT a AS qa')]+r"""SELECT rpad('qqqq',985,'x') AS qa \gset
"""
    sub+=probe[probe.index('PREPARE sweep_lookup'):probe.rindex('SELECT a AS qa')]+'DROP INDEX t_by_id;\n'
    assert f'i={n} THEN 12345'in setup and '12346'not in sub and sub.count('EXPLAIN ')==25
    return setup,sub,[[a,i]for a,i in labels if not a.startswith('hot_')]
def cases():yield from c.cases('prefix_alias',jobs,render,AUX)
ARMS=('t_a','t_by_id','t_x','t_u')
def arms(f,v):
    return [f[v,'prefix_force_'+j][0]['b']for j in ARMS]
def report(xs):
    for tag,x,f,meta in xs:
        print(tag,x['aux']['candidates'],x['aux']['locale'],
              [(f[v,'prefix'][0]['path'],f[v,'prefix'][0]['b'])for v in NAMES],arms(f,'base'))
if __name__=='__main__':
    if '--guest'in sys.argv:c.run(jobs,render,AUX)
    else:report(list(cases()))
