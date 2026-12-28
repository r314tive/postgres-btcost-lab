"""Reconstruct every cache decision using separately prepared controls.
No EXPLAIN latencies enter the recursion. All costs in cents of a planner unit.
"""
from pathlib import Path
from collections import Counter
import hashlib
from validate_density import compare
import cacheflip_hold as hold, cacheflip_core as c, cacheflip_test as test
import cacheflip_anchor as anchor, cacheflip_price as risk, cacheflip_pivot as pivot, cacheflip_demo as demo
R=Path(__file__).resolve().parents[1]
def builds():
    for v in ['btmatch','btvisits','btvalue','btvisitvalue']:
        patch=(R/(v+'.patch')).read_bytes()
        sig=hashlib.sha256(patch).hexdigest().encode()
        ok=(R/'checks'/f'{v}-8-PASS.txt').read_bytes()
        diff=(R/'checks'/f'{v}-32-FAIL.txt').read_bytes()
        assert b'All 243 tests passed' in ok and b'30 of 243 tests failed' in diff and sig in ok and sig in diff
        print(v,compare((R/'checks'/f'{v}-32-diff.txt').read_bytes()))
    assert patch==(R/'btvalue.patch').read_bytes()+(R/'btvisits.patch').read_bytes()
def replay(module,n):
    xs=list(module.cases())
    assert len(xs)==n==len(list((R/'evidence').glob(module.__name__+'-*.json.gz')))
    totals=Counter()
    for tag,x,z,cnt,f,trace in xs:
        q=x['params'];p=x['physical'][-1]['relpages']
        assert q['n']==x['physical'][-1]['reltuples']
        assert q['actual']==next(r['n_distinct'] for r in x['stats']if r['attname']=='tenant_id')
        totals['calls']+=sum(map(len,z.values()))
        totals['series']+=len(z)
        totals['controls']+=sum(map(len,f.values()))
        totals['auto_plans']+=len(trace)*2
        for tail in c.TAIL:
            l,r=[c.seq(q,tail,b)for b in c.PFX]
            assert l[10:]==r[10:] and l[:10]==r[:10][::-1] and sorted(l)==sorted(r)
        for v in module.NAMES:
            g=f[v,'generic','native',1][0];gen=round(100*g['cost'])
            assert all((u['path'],u['cost'])==(g['path'],g['cost']) for k in range(1,9)for u in f[v,'generic','native',k])
            if v in ['btvisits','btvisitvalue']:
                price=risk.price(q['n'],p,q['actual'])[0]+4.0125
                for mode in ('custom','generic'):
                    for k in range(1,9):
                        assert abs(price-f[v,mode,'i',k][0]['cost'])<.0051
                        totals['checked_I']+=1
            if v in ['btvalue','btvisitvalue']:
                parent='base' if v=='btvalue'else 'btvisits'
                for (ver,mode,act,k),u in f.items():
                    if v==ver:assert c.plan(u[0])==c.plan(f[parent,mode,act,k][0])
            for a,b in c.CELLS:
                total=num=0
                for pos,k in enumerate(c.seq(q,a,b),1):
                    custom=round(100*f[v,'custom','native',k][0]['cost'])
                    guard=(v in ['btvalue','btvisitvalue'] and g['path'] in ('a','ba') and q['sizes'][k-1]*64>q['n'])
                    if num>=5 and not guard:
                        # Two rounded quantities per comparison each with half a cent of possible error.
                        totals['near']+=abs(num*gen-total)<=num
                    if num<5 or num*gen>=total or guard:
                        mode='custom';num+=1;total+=custom+500
                    else:mode='generic'
                    u=trace[v,a,b,pos]
                    assert u['mode']==mode,(tag,v,a,b,pos)
                    delta=u['b']-f[v,mode,'native',k][0]['b']
                    if delta:totals['delta_B_'+str(delta)]+=1
                assert cnt[v,a,b]==num
                totals['histories']+=1
    print(module.__name__,dict(totals))
    return totals
def swaps():
    xs=list(pivot.cases());pairs={};count=0
    for tag,x,z in xs:
        q=x['params'];aux=x['aux']
        count+=sum(map(len,z.values()))
        swap=q['swap']
        sig=aux['same'],sorted(aux['groups']),q['actual'],x['physical'][-1]['relpages'],q['n']
        assert pairs.setdefault(q['source'],sig)==sig
        assert aux['leaves'][86][:2]==[88,3100009264 if swap else 0]
        ends=[];n=0
        for i,j in enumerate(aux['groups'][:-1],1):
            n+=j
            if n%261==0:ends.append(i)
        assert ends==([]if swap else [87])
        for k in range(1,9):
            for r in z['btmeter',k,'i']:
                state=tuple(r[i] for i in ('search','pages','forced2','b'))
                assert state==((126,126,0,253)if swap else(86,126,10179,213))
            assert z['btvisits',k,'i'][0]['cost']==(585.41 if q['extra'] else 585.15)
    assert len(pairs)==2 and len(xs)==4 and count==11264
    print('pivot',count)
if __name__=='__main__':
    builds()
    swaps()
    assert len(list(demo.cases()))==2
    t=sum([replay(lib,n)for lib,n in [(anchor,8),(test,15),(hold,16)]],Counter())
    assert [t[k]for k in ('calls','series','controls','auto_plans','histories')]==[707616,16848,51136,78624,936]
    print('validated',dict(t))
