"""Ablation of competing paths and two total-cost policies."""
from pathlib import Path
import sys,gzip,json,hashlib,math
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'notes'))
import protocol,counters,onlykey
NAMES=['base','livehint','interval','cap']
def jobs():
    for tag,b,p in onlykey.jobs():
        yield tag,b,p,'only'
    for tag,b,p in counters.next_jobs():
        if p['reader']=='cache' and (p['writer']=='flush' or p['sample']!='after'):
            yield tag,b,p,('twins' if p['sample']=='twin' else 'append' if p['op']=='append' else 'update' if p['sample']=='before' else 'after')
def score(rec,group):
    if group=='only':return onlykey.score(rec)
    z=protocol.score(rec)
    assert all(y['valid'] for q in z.values() for y in q.values())
    assert all(len({tuple(sorted(y['forced'].items())) for y in q.values()})==1 for q in z.values())
    return z
def audit(versions=NAMES,prefix='budget-'):
    groups={}
    witness=None
    for tag,b,p,group in jobs():
        rec=json.loads(gzip.decompress((ROOT/'evidence'/(prefix+tag+'.json.gz')).read_bytes()))
        vs=rec['order']
        assert set(vs)==set(versions) and list(rec['plans'])==vs and rec['params']==p and rec['block']==b
        assert rec['patches']=={v:'9a96fa1fb5bb' if v=='base' else hashlib.sha256((ROOT/(v+'.patch')).read_bytes()).hexdigest() for v in vs}
        a,r=(onlykey.render if group=='only' else counters.render)(p).split('SET random_page_cost',1)
        assert (a,'SET random_page_cost'+r.replace("ROLLBACK PREPARED 'bt_hold';",""))==(rec['setup'],rec['probe'])
        assert rec['pin']==1 and len({json.dumps(x,sort_keys=True) for x in rec['counters'].values()})==1
        z=score(rec,group)
        if tag=='only-v021-before':
            assert p['mode']=='generic'
            witness=min(max(z[q]['base'][a]/min(z[q]['base']['u'],z[q]['base']['seq']) for q in z)
                        for a in ('u','seq'))
            assert witness==52/29
        for q,x in z.items():
            for v,y in x.items():
                groups.setdefault(group,{}).setdefault(v,[]).append((y['regret'],y['b']/x['base']['b'],tag,q))
        print(tag,[(q,[x[v]['b'] for v in versions]) for q,x in z.items()])
    for g,by_v in groups.items():
        for v,lst in by_v.items():
            print(g,v,len(lst),max(lst),'max ratio to base',max(x[1] for x in lst))
    for v in versions:
        rows=[x for by_v in groups.values() for x in by_v[v]]
        worst=max(x[0] for x in rows)
        if v=='cap':
            assert worst==witness and len(rows)==86
        print('all',v,len(rows),'max R',worst,'better, equal, worse',
              [sum((x[1]>1)-(x[1]<1)==k for x in rows) for k in (-1,0,1)])
if __name__=='__main__':audit()
