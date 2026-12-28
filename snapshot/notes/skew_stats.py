"""Control the marginal stats, keeping the data, indexes and probes fixed."""
import sys
if __package__:
    from . import skew
else:
    import skew
original=skew.render
NAMES=['base','locality']
PREFIX='freq-'
def jobs():
    for tag,b,p in skew.jobs():
        if p['width']!=1090 or p['rare']!=1:continue
        for slot in ('d','mcv'):
            yield tag+'-'+slot,b,dict(p,slot=slot)
def render(p):
    load,probe=original(p)
    assert p['slot'] in ('d','mcv')
    extra=''
    if p['slot']=='mcv':
        extra=rf""",
    'most_common_vals', ARRAY[(SELECT a FROM t WHERE id=1)]::text,
    'most_common_freqs', ARRAY[({p['n']-p['rare']}::float8/{p['n']})::real]"""
    return load+rf"""SELECT 1 / (pg_catalog.pg_restore_attribute_stats(
    'schemaname','public','relname','t','attname','a',
    'inherited',false,'n_distinct',2::real{extra})::int) AS restored \gset
""",probe
def audit():
    reference={tag:(x,z) for tag,x,z in skew.cases()}
    visibility=[]
    for tag,x,z in skew.cases(NAMES,PREFIX,jobs,render):
        y,orig=reference[tag.rsplit('-',1)[0]]
        def sizes(a):
            return [{k:v for k,v in j.items() if k!='relallvisible'} for j in a['physical']]
        assert sizes(x)==sizes(y) and x['probe']==y['probe']
        if x['physical']!=y['physical']:visibility.append(tag)
        assert [s for s in x['stats'] if s['attname']!='a']==[s for s in y['stats'] if s['attname']!='a']
        s=next(s for s in x['stats'] if s['attname']=='a')
        assert s['n_distinct']==2 and s['avg_width']==1094 and s['null_frac']==0
        if x['params']['slot']=='d':assert s['most_common_freqs'] is None
        else:assert abs(s['most_common_freqs'][0]-14999/15000)<1.e-7
        print(tag,[(k,[q[v]['b'] for v in NAMES]) for k,q in z.items()])
    print('relallvisible differs from independent baseline',visibility)
    skew.audit(NAMES,PREFIX,jobs,render)
if __name__=='__main__':
    if '--guest' in sys.argv:
        skew.render=render
        skew.guest_run()
    else:audit()
