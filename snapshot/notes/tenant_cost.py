"""Independent cost reconstruction for the fixed 3-way held, ANALYZEd workload.

This predicts EXPLAIN Total Cost for each known node shape, not execution time.
No imports of cost patches, binaries, or the database. Integer-height inputs
are calibrated once per schema and never from the price being checked.
"""
import math,json,sys,gzip
from pathlib import Path
import tenant
from math import ceil,log2,sqrt
def prices(x,v,q):
    p=x['params']
    h,uidx,vidx=x['physical']
    n=p['n']
    assert [t['reltuples'] for t in (h,uidx,vidx)]==[n]*3 and p['horizon']=='held'
    assert all(t['relpages']==t['bytes']//(1024*x['block']) for t in (h,uidx,vidx))
    st={s['attname']:s for s in x['stats']}
    assert st['code']['n_distinct']==st['ver']['n_distinct']==-1
    hpages,hu,hv=h['relpages'],uidx['relpages'],vidx['relpages']
    r=p['rpc']
    d=st['tenant']['n_distinct']
    d=round(-d*n if d<0 else d)
    assert d==p['tenants']
    ct=x['counters'][v]
    dead=min(ct['n_dead_tup'],ct['n_tup_upd']-ct['n_tup_hot_upd'])
    assert dead>0 and ct['n_live_tup']>0
    m=hpages-h['relallvisible']
    assert m>1
    density=(1024*x['block']-24)//(28+sum(y['avg_width'] for y in st.values()))
    item=.0075
    def descent(levels):
        return .0025*(ceil(log2(n))+50*levels)
    def heap(i,key,adjust=1.0):
        plan=x['plans'][v][q+'_force_'+i]['Plan']
        assert plan['Plan Rows']==1
        if plan['Node Type']=='Bitmap Heap Scan':
            return r+.015+.00025
        assert plan['Node Type']=='Index Scan'
        correlation=st[key]['correlation']*adjust
        return r+correlation**2*(ceil(hpages/n)-1)+.0125
    # U, using calibrated levels for each index (t000391 U is one level deeper).
    start=descent(3 if n==35 else 2)
    if v=='base':
        u=start+item+r*ceil((hu-1)/n)
    else:
        t=min(n,1+max(0,m-ceil(n/density)))
        pu=ceil(t*min(n,hu-1)/n)
        low=start+item+2*r
        stress=start+item*t+r*(pu+1)
        hcost=min(m,ceil(dead/density))
        high=stress+hcost
        if v=='livehint':
            u=high-r
        elif v=='cap':
            u=min(high,low+2*r)-r
        elif v=='interval':
            u=sqrt(low*high)-r
        else:
            assert v in ['envelope','occupancy','locality']
            u=sqrt(low*max(stress,low+hcost))-r
    # V. If the skip is rejected, the range is the entire index.
    live=max(1,ceil((hv-1)*n/(n+dead)))
    changes=ct['n_tup_newpage_upd']
    chain_count=ceil(changes/m)
    if v=='occupancy':
        d=min(d,live)
    if v=='locality' and chain_count<=live and changes<ct['n_tup_upd']-ct['n_tup_hot_upd']:
        d=min(d,live+max(0,chain_count-1))
    if d+1>hv:
        scans=1
        items=n
        pages=hv-1
    else:
        scans=min(1+d,ceil(hv*.3333333))
        items=scans
        pages=min(hv,ceil(2*hv*scans/(2*hv+scans)))
    ver=descent(2)*scans+item*items+r*pages
    return {'u':u+heap('u','code'),'ver':ver+heap('ver','tenant',.75),'seq':hpages+.015*n}
def audit(prefix,glob='v*.json.gz',strict=True):
    worst=(0.,'')
    errors=[]
    count=0
    files=list(sorted((tenant.ROOT/'evidence').glob(prefix+glob)))
    for f in files:
        x=json.loads(gzip.decompress(f.read_bytes()))
        for v in x['order']:
            for q in ['hot','cold']:
                costs=prices(x,v,q)
                for i,y in costs.items():
                    a=x['plans'][v][q+'_force_'+i]['Plan']['Total Cost']
                    count+=1
                    worst=max(worst,(abs(a-y),f'{f.stem} {v} {q} {i}'))
                    if abs(a-y)>.005001:
                        errors.append((f.name,v,q,i,y,a))
    print(prefix,len(files),'cases,',count,'total costs,',len(errors),'outside EXPLAIN rounding, max',worst)
    if errors:print(*errors[:4],sep='\n')
    if strict:assert not errors
    return len(files)
if __name__=='__main__':
    for prefix,n in [('tenant-',30),('occ-',30),('spreadtenant-',18),('cross-',20),('guard-',18),('guard-tenant-',30)]:
        assert audit(prefix)==n
