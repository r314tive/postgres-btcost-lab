"""Extension to control when catalog statistics are collected in a paired trial."""
from pathlib import Path
import gzip,json,hashlib,sys,math
if '--guest' not in sys.argv:
    ROOT=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(ROOT))
import versions_sweep,wide_sweep
original_versions=versions_sweep.render
original_wide=wide_sweep.render
def versions(p):
    assert p['horizon']=='held' and p['sample'] in ('before','after')
    s=original_versions(p)
    anchor='CREATE INDEX acct_ver ON acct (tenant, ver);'
    final='VACUUM (INDEX_CLEANUP ON, TRUNCATE OFF, ANALYZE) acct;'
    assert s.count(anchor)==s.count(final)==1
    s=s.replace(anchor,anchor+'\nANALYZE acct;')
    return s.replace(final,'ANALYZE acct;' if p['sample']=='after' else '')
def wide(p):
    assert p['stats']=='stale' and 2<=p['ratio']<=20
    first=p['n']//4
    s=original_wide(p)
    assert s.count('pos <= '+str(first)+' ')==1 and s.count('pos > '+str(first)+' ')==1
    for op in ('<=','>'):
        s=s.replace('pos '+op+' '+str(first)+' ','pos '+op+' '+str(p['n']//p['ratio'])+' ')
    return s
def jobs():
    for anchor in (54,41,21,19):
        case=json.loads((ROOT/'summaries'/f't{anchor:06}.json').read_bytes())
        for sample in ('before','after'):
            yield f'age-v{anchor:03}-{sample}',case['block'],dict(case['params'],sample=sample)
    ref=json.loads((ROOT/'summaries/t000150.json').read_bytes())
    for i,(n,r) in enumerate([(21319,2),(21319,3),(21319,5),(21319,8),(21319,12),(21319,16),(18373,7),(24013,5),(21001,4),(18004,4)]):
        yield f'age-w{n}-{r}',8,dict(ref['params'],ratio=r,n=n,distinct=n//2,seed=round(.314159+i*.014,6))
def second():
    for tag,b,p in jobs():
        yield tag.replace('age-','bound-'),b,p
    for n in (36,78,100,500):
        case=json.loads((ROOT/'summaries/t000019.json').read_bytes())
        yield f'bound-n{n}-before',8,dict(case['params'],n=n,sample='before')
def verify(bounded=False):
    import protocol
    names=['base','excess','growth']+(['bounded'] if bounded else [])
    groups={}
    for tag,b,p in (second() if bounded else jobs()):
        f=ROOT/'evidence'/(tag+'.json.gz')
        x=json.loads(gzip.decompress(f.read_bytes()))
        vs=x['order']
        assert set(vs)==set(names) and list(x['plans'])==vs and x['block']==b and x['params']==p
        assert x['patches']=={v:'9a96fa1fb5bb' if v=='base' else hashlib.sha256((ROOT/(v+'.patch')).read_bytes()).hexdigest() for v in vs}
        if p['family']=='wide':
            s=wide(p)
            a=s[s.index("SET random_page_cost"):s.index('SELECT a AS qa')]
            probe=a[:a.index('CREATE TABLE t')]+s[s.index('SELECT a AS qa'):s.index('DROP TABLE :"lab".t;')]+"DROP INDEX t_by_id;\n"
            label='full'
        else:
            a,r=versions(p).split('SET random_page_cost',1)
            probe='SET random_page_cost'+r.replace("ROLLBACK PREPARED 'bt_hold';","")
            label='hot'
        assert (a,probe)==(x['setup'],x['probe'])
        assert x['pin']==int(label=='hot')
        z=protocol.score(x)
        assert all(y['valid'] for q in z.values() for y in q.values())
        assert all(len({tuple(sorted(y['forced'].items())) for y in q.values()})==1 for q in z.values())
        if label=='full':
            t=x['physical'][0];h=t['bytes']//(1024*b)
            g=h/t['relpages'];d=3
            n=round(g*t['reltuples'])
            diff=h-t['relallvisible']-math.ceil(n/d)
            assert h==math.ceil(p['n']/d) and t['reltuples']==p['n']//p['ratio']
            assert diff<=math.ceil(g)-1
            extra=(t['relpages'],h,n,diff,math.ceil(g)-1)
        else:
            t=x['physical'][0]
            extra=(t['relpages'],t['bytes']//(1024*b),t['reltuples'],t['relallvisible'])
        group='insert' if label=='full' else p['sample']
        groups.setdefault(group,[]).extend(z.values())
        print(tag,extra,[z[label][v]['b'] for v in names],z[label]['growth']['forced'])
    for group,rows in groups.items():
        print(group, len(rows),'queries, max R', {v:max(q[v]['regret'] for q in rows) for v in names})
if __name__=='__main__':
    if '--guest' in sys.argv:
        versions_sweep.render=versions
        wide_sweep.render=wide
        import guest
    else:verify('--bounded' in sys.argv)
