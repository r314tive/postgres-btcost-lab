"""Same data and visible catalog options, different physical histories.
Each pair has identical NDV, MCV values and frequencies as well as row
and index cardinalities. K=P-1 or P. No heap rewrite between designs.
"""
import sys,math
if __package__:from . import separator_wire as s,separator_cost as sc
else:import separator_wire as s,separator_cost as sc
NAMES=s.NAMES
V=s.V
g=s.g.g
hp=s.hp
DESIGN=(
 (8,71,253,91,157,[32,65,123,218,285,359,486,682]),
 (32,17,895,92,229,[8,21,36,55,94,128,245,396]),
 (8,37,240,88,122,[18,36,72,109,153,213,284,440]),
 (32,19,889,87,162,[13,23,41,71,101,178,327,503]),
 (8,26,232,89,219,[7,25,48,70,113,158,198,325]),
 (32,17,905,93,187,[11,20,33,63,106,166,290,478]))
def jobs():
    for idx,(b,k,per,alt,w,sizes)in enumerate(DESIGN):
        n=k*per
        L=sc.cap(b)
        m=1+(n-2)//L
        group=f'pack-b{b}-k{k}-g{per}'
        ranks=[(per-1)*((5*j+idx+1)%8)//7 for j in range(8)]
        assert k in (m+1,m+2) and sum(sizes)+10<n
        for swap in (idx%2,1-idx%2):
            ff=alt if swap else 90
            cap=sc.cap(b,ff)
            assert m==1+(n-2)//cap
            cuts=[j for j in range(1,m) if not j*cap%per]
            tag=group+f'-ff{ff}'
            q=dict(tag=tag,k=23,initial=92,n=n,actual=k,extra=0,block=b,per=per,width=w,
                   group=group,layout='fan',panel='pack',hook=hp.d.c.LIB,hook_build=hp.d.c.BUILD,
                   arms=hp.p.p.ARM,meter=hp.d.PLUGIN[str(b)],client=g.old.u.pr.CLIENT[str(b)],
                   ff=ff,swap=swap,L=L,cap=cap,leaves=m,target_pages=m+2,groups=[per]*k,
                   ranks=ranks,offsets=[r*k for r in ranks],sizes=sizes.copy(),cuts=cuts,
                   cut=cuts[0] if cuts else m,salt=14339+idx*937,head_a=1,ndv_a=9)
            yield tag,s.sample(dict(hp.p.v.params(q,'pack'),plate='pack'))
def fixture(q):
    sql=g.fixture(q)
    assert sql.count('REINDEX TABLE t;')==1
    return sql.replace('REINDEX TABLE t;',f"""ALTER INDEX t_by_id SET (fillfactor={q['ff']});
REINDEX TABLE t;
ALTER INDEX t_by_id SET (fillfactor=90);""")+r"""
SELECT 1 / ((reloptions=ARRAY['fillfactor=90'])::int) AS current_option
 FROM pg_class WHERE oid='t_by_id'::regclass \gset
SELECT 1 / ((cardinality(most_common_freqs)=n_distinct AND null_frac=0)::int) AS all_present
 FROM pg_stats WHERE schemaname=current_schema() AND tablename='t' AND NOT inherited
 AND attname='tenant_id' \gset
"""
def render(q):
    params=dict(q,tag=q['group'])
    _,client,labels=s.u.pr.render(params)
    load,probe,lb=s.d.render1(params,fixture(q))
    tests,ex=hp.d.v.p.batch(dict(params,arms=['native'],reps=1))
    tests=tests.replace('force_custom_plan','force_generic_plan')
    text=client+'--BOUNDARY--\nSELECT 1 AS complete \\gset\n--FORCED--\n'+probe+tests
    return load,hp.p.keys(q,text),[['client',*r]for r in labels]+[['meter'if r[3]else'forced',*r[:3]]for r in lb]+[['generic',*r]for r in ex]
def cases():yield from s.cases('separator_fill',jobs,render)
if __name__=='__main__':
    if '--guest'in sys.argv:s.run(jobs,render)
    else:s.brief(list(cases()))
