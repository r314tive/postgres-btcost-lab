"""Verify the independent surcharge and control paths with saved JSON plans."""
from collections import Counter
import struct
if __package__:
    from . import pricepaths as p
else:
    import pricepaths as p
def f4(x):
    return struct.unpack('f',struct.pack('f',x))[0]
def price(x):
    h=next(y for y in x['physical'] if y['relname']=='t')
    st=next(y for y in x['stats'] if y['attname']=='a')
    n,P=h['reltuples'],h['relpages']
    d=f4(st['n_distinct'])
    d=round(-n*d) if d<0 else round(d)
    mcv=list(map(f4,st['most_common_freqs']))
    assert 0<len(mcv)<=d and st['null_frac']==0
    def w(p):
        q=p*n
        return x['params']['rpc']*min(P,2*P*q/(2*P+q))+.015*q
    a=sum(map(w,mcv))
    b=sum(v*w(v) for v in mcv)
    if d>len(mcv):
        u=max(0,1-sum(mcv))
        tail=w(u/(d-len(mcv)))
        a+=(d-len(mcv))*tail
        b+=u*tail
    return .5*(b-a/d)
def tree(node):
    return (node['Node Type'],node.get('Index Name'),node['Plan Rows'],
            tuple(tree(y) for y in node.get('Plans',[])))
def audit():
    xs=list(p.cases())
    seen=Counter()
    err=[]
    changed=[]
    for tag,x,z in xs:
        delta=price(x)
        plans=x['plans']
        for k,raw in plans['base'].items():
            if '_force_' not in k:continue
            base=raw['Plan']
            v=plans['riskall'][k]['Plan']
            idx=k.split('_force_')[1]
            active=idx in ('t_a','t_x','t_u') and not (k.startswith('full') and idx=='t_u')
            same=tree(base)==tree(v)
            if not same:
                assert (base['Node Type'],v['Node Type'])==('Bitmap Heap Scan','Index Scan')
                seen['tree changed']+=1
            da=v['Total Cost']-base['Total Cost']
            dp=plans['riskpage'][k]['Plan']['Total Cost']-base['Total Cost']
            seen['changed' if active else 'stable']+=1
            if abs(da-dp)>.011:seen[idx+' differs']+=1
            if active:(err if same else changed).append((abs(da-delta),tag,k,da,delta))
            else:assert da==0,(tag,k,da)
        a=z['prefix_common']
        print(tag[:3],round(delta,4),*[a[v]['path'] for v in p.NAMES])
    assert max(err)[0]<.011
    print('forced observations',seen,'same tree',len(err),'max error',max(err))
    print('changed path',len(changed),'max residual',max(changed))
if __name__=='__main__':audit()
