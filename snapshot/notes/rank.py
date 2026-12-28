"""Restore correlation with a true full-table rank, compare to no correlation."""
import sys
if __package__:
    from . import skew,skew_stats
else:
    import skew,skew_stats
NAMES=['base','center']
PREFIX='rank-'
def jobs():
    for b,n,k,seed in [(8,15000,128,.442),(32,15521,120,.219),(8,15521,120,.219)]:
        for mode in ('custom','generic'):
            w=1090 if n==15000 else 1021
            for slot in ('d','mcv'):
                p=dict(family='skew',n=n,rare=1,tenants=k,width=w,seed=seed,mode=mode,rpc=4,slot=slot)
                yield f'b{b}-w{w}-{mode[0]}-k{k}-r1-{slot}',b,p
def render(p):
    load,probe=skew_stats.render(p)
    return 'SET synchronous_commit = on;\n'+load+r"""SELECT 1 / (pg_catalog.pg_restore_attribute_stats(
    'schemaname','public','relname','t','attname','a',
    'inherited',false,'correlation',(SELECT corr(x,y)::real FROM
        (SELECT row_number() OVER (ORDER BY a,ctid) AS x,
                row_number() OVER (ORDER BY ctid) AS y FROM t) ranked))::int) AS restored \gset
""",probe
def audit():
    if __package__:from . import clean
    else:import clean
    ctrl={tag:(x,z) for tag,x,z in skew.cases(clean.NAMES,clean.PREFIX,clean.jobs,clean.render)}
    for tag,x,z in skew.cases(NAMES,PREFIX,jobs,render):
        y,w=ctrl[tag]
        assert x['physical']==y['physical'] and x['probe']==y['probe']
        def attr(a):return next(u for u in a['stats'] if u['attname']=='a')
        r=attr(x)['correlation']
        assert .9995<r<=1 and attr(y)['correlation'] is None
        if x['params']['width']==1021:
            assert r==attr(ctrl[tag.replace('1021','1020').rsplit('-',1)[0]+'-raw'][0])['correlation']
        assert [dict(u,correlation=None) if u['attname']=='a' else u for u in x['stats']]==y['stats']
        print(tag,r,'residual',[(w[k]['base']['b'],z[k]['base']['b']) for k in ('residual_common','residual_rare')])
    skew.audit(NAMES,PREFIX,jobs,render)
if __name__=='__main__':
    if '--guest' in sys.argv:
        skew.render=render
        skew.guest_run()
    else:audit()
