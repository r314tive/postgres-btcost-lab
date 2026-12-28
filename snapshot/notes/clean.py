"""Independent loads with synchronous commits, checking visibility and frequencies."""
import sys
if __package__:
    from . import skew,skew_stats
else:
    import skew,skew_stats
original=skew.render
NAMES=['base','locality','suffix','center']
PREFIX='clean-'
def jobs():
    for b,n,k,seed in [(8,15000,128,.442),(32,15521,120,.219),(8,15521,120,.219)]:
        for mode in ('custom','generic'):
            for w in ([1090] if n==15000 else [1020,1021]):
                for slot in (['raw'] if w==1020 else ['raw','d','mcv']):
                    p=dict(family='skew',n=n,rare=1,tenants=k,width=w,seed=seed,mode=mode,rpc=4,slot=slot)
                    yield f'b{b}-w{w}-{mode[0]}-k{k}-r1-{slot}',b,p
def render(p):
    load,probe=(original if p['slot']=='raw' else skew_stats.render)(p)
    return 'SET synchronous_commit = on;\n'+load,probe
def audit():
    seen={}
    for tag,x,z in skew.cases(NAMES,PREFIX,jobs,render):
        p=x['params']
        t=next(j for j in x['physical'] if j['relname']=='t')
        assert t['relallvisible']==t['relpages'],(tag,t)
        ref=(x['physical'],x['probe'],[s for s in x['stats'] if s['attname']!='a'])
        assert seen.setdefault(tag.rsplit('-',1)[0],ref)==ref,tag
        s=next(s for s in x['stats'] if s['attname']=='a')
        assert s['avg_width']==p['width']+4 and s['null_frac']==0
        assert s['n_distinct']==(-1 if p['width']>1020 and p['slot']=='raw' else 2),(tag,s)
        if p['slot']=='mcv' or p['width']==1020:
            assert abs(s['most_common_freqs'][0]-(p['n']-1)/p['n'])<1.e-7
        else:assert s['most_common_freqs'] is None
        print(tag,s['n_distinct'],[q['center']['b'] for q in z.values()])
    skew.audit(NAMES,PREFIX,jobs,render)
if __name__=='__main__':
    if '--guest' in sys.argv:
        skew.render=render
        skew.guest_run()
    else:audit()
