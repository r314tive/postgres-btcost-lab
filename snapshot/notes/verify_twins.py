"""Offline check of the side experiments packaged with the PG lab."""
import gzip, json, hashlib, sys, itertools
from fractions import Fraction as F
from pathlib import Path
R=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(R))
from dispersion import distributed
def buffers(x):
    return sum(x[k+' '+action+' Blocks'] for k,action in itertools.product(('Shared','Local'),('Hit','Read')))
def shape(x):
    keys=('Node Type','Index Name','Index Cond','Filter','Recheck Cond','Startup Cost','Total Cost','Plan Rows','Plan Width','Scan Direction')
    return tuple(x.get(k) for k in keys),tuple(map(shape,x.get('Plans',[])))
def read(tag):
    x=json.loads(gzip.decompress((R/'evidence'/(tag+'.json.gz')).read_bytes()))
    assert set(x['order'])=={'base','excess','pressure'} and list(x['plans'])==x['order']
    assert x['patches']=={v:'9a96fa1fb5bb' if v=='base' else hashlib.sha256((R/(v+'.patch')).read_bytes()).hexdigest() for v in x['order']}
    a,b=distributed(x['params']).split('SET random_page_cost',1)
    assert a==x['setup'] and 'SET random_page_cost'+b.replace("ROLLBACK PREPARED 'bt_hold';","")==x['probe']
    for v,z in x['plans'].items():
        assert len(z)==6
        for key,p in z.items():
            n=p['Plan']
            assert n['Actual Rows']==n['Actual Loops']==1
            if '_force_' in key:assert n['Index Name']=='acct_'+key.split('_force_')[1]
    return x
def test_twins():
    for mode in ('custom','generic'):
        a,b=[read(f'twin-{mode}-{k}') for k in (7,6)]
        assert all(a[t]==b[t] for t in ('order','patches','physical','stats','block','probe','pin'))
        assert {k for k in a['params'] if a['params'][k]!=b['params'][k]}=={'focus_key'}
        assert a['pin']==1 and a['block']==8 and a['params']['mode']==mode
        assert [p['relpages'] for p in a['physical']]==[200,57,41]
        assert a['setup'].count('EXCEPT ALL')==b['setup'].count('EXCEPT ALL')==2
        for v in a['order']:
            p,q=a['plans'][v],b['plans'][v]
            for key in p:assert shape(p[key]['Plan'])==shape(q[key]['Plan'])
            for z,expected in [(p,154),(q,4)]:
                assert buffers(z['hot_force_u']['Plan'])==expected
                assert buffers(z['hot_force_ver']['Plan'])==7
                assert buffers(z['cold_force_u']['Plan'])==3 and buffers(z['cold_force_ver']['Plan'])==5
                assert buffers(z['hot']['Plan'])==(7 if v=='excess' else expected)
                assert ('$1' in z['hot_force_u']['Plan']['Index Cond'])==(mode=='generic')
        print(mode,'identical recorded features and costs, measured U=(154,4), V=(7,7)')
    pure_u,pure_v=F(154,7),F(7,4)
    p=(pure_v-1)/(pure_v+pure_u-2)
    assert 1+p*(pure_u-1)==1+(1-p)*(pure_v-1)==F(50,29)
    print('deterministic minimax',min(pure_u,pure_v),'mixed',F(50,29),'p(U)',p,'mean crossover',F(7-4,154-4))
def controls():
    for src in ('046','067'):
        for r in ([1.1,2.65,2.655,2.656,2.68,2.69,4] if src=='046' else [1.1,4]):
            x=read(f'seq-{src}-{r}')
            for v,z in x['plans'].items():
                for label in ('hot','cold'):
                    n=z[label]['Plan']
                    assert n['Node Type']==('Index Scan' if 1.01*(2*r+.16)<5.525 else 'Seq Scan')
                    assert buffers(n)==(2 if r<=2.655 else 5)
    for f in sorted((R/'evidence').glob('spread-*.json.gz')):
        x=read(f.name[:-8])
        assert all(buffers(z['hot_force_u']['Plan'])==buffers(x['plans']['base']['hot_force_u']['Plan']) for z in x['plans'].values())
    print('controls OK')
if __name__=='__main__':
    assert __debug__
    test_twins()
    controls()
