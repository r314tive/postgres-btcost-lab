"""Old exploratory records t000000..t002439 only. No database or live timings.
Run python -B notes/prefix_engineering.py. Extrapolates plain scan costs
for a specific generated shape, without reimplementing add_path().
"""
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path
from statistics import median
import struct

R=Path(__file__).resolve().parents[1]


def f4(x):
    return struct.unpack('=f',struct.pack('=f',x))[0]


def generated_groups(n,d):
    # Existing setup sorts the padded decimal prefix, the other columns only
    # permute within a group. For these sizes ANALYZE observes the whole batch.
    left=n//4
    sizes=[]
    for j in range(d):
        count=min(left,n//d+int(1<=j<=n%d))
        sizes.append(count)
        left-=count
        if not left: break
    return sizes,min(12345,n)%d


def buffers(p):
    return sum(p.get(s+' '+op+' Blocks',0)
               for s in ('Shared','Local')for op in ('Hit','Read'))


def plain_price(arm,x,old,N,m):
    scans=2 if arm=='t_x' else 1
    rpc=x['params']['rpc']
    pages=next(v['bytes']//(1024*x['block'])for v in x['physical'] if v['relname']==arm)
    assert pages >= 3*scans
    def charge(per):
        p=math.ceil(per*(pages-1)/N)
        fetched=min(pages,math.ceil(p*scans*2*pages/(2*pages+p*scans))) if scans>1 else p
        return p, fetched*rpc + per*scans*.0075
    p0,c0=charge(1)
    p1,c1=charge(max(1,round(m/scans)))
    return (old,old+c1-c0,p0,p1)


def collect():
    records=[]
    totals=Counter()
    for i in range(2440):
        tag=f't{i:06d}'
        s=json.loads((R/'summaries'/f'{tag}.json').read_bytes())
        assert s['id']==tag and s['kind'] in {'grid','neighbor','anchor','retest'}
        q=s['params']
        totals[q['family']]+=1
        if (q['family']!='wide' or q['mode']!='custom' or q['stats']!='stale'
                or q['width']>1020):continue
        with gzip.open(R/'records'/f'{tag}.json.gz') as f:
            x=json.load(f)
        assert q==x['params'] and x['patches']['base']=='9a96fa1fb5bb'
        z=x['plans']['base']
        stat=next(v for v in x['stats'] if v['attname']=='a')
        D=stat['n_distinct']
        if not 0<D<=100:continue
        if q['layout']!='sorted':
            # No MCV identities in these files. Just check the original route.
            assert z['prefix']['Plan'].get('Index Name')=='t_by_id'
            assert z['prefix_force_t_u']['Plan']['Total Cost']>400
            totals['random small D']+=1
            continue
        totals['sorted small D']+=1
        n=q['n']
        groups,j=generated_groups(n,q['distinct'])
        if j<len(groups):continue
        heap=x['physical'][0]
        old=heap['reltuples']
        H=heap['bytes']//(1024*x['block'])
        N=round(H*(old/heap['relpages']))
        assert heap['relname']=='t' and old==sum(groups) and N>=2*old
        assert len(groups)==D and min(groups)>=2 and old<30000
        assert 'CREATE INDEX t_by_id ON t (tenant_id, id)' in x['probe']
        miss=max(0.,1.-sum(f4(k/old) for k in groups))
        assert miss*N<.5
        m=old/D
        target=z['prefix']['Plan']
        idx=target['Index Name']
        assert idx in ('t_a','t_u')
        assert target['Rows Removed by Filter']+1==n//q['distinct']+int(1<=j<=n%q['distinct'])
        assert target['Total Cost']==z['prefix_force_'+idx]['Plan']['Total Cost']
        # Prefix creates a fourth index after the snapshot. Its build can
        # refresh the heap's catalog size. Treat both row estimates separately.
        plans={}
        refreshed={}
        for arm in (['t_u','t_x','t_a'] if q['extra'] else ['t_u','t_x']):
            pl=z['prefix_force_'+arm]['Plan']
            assert pl['Node Type']=='Index Scan' and pl['Index Name']==arm
            ref=next(v for v in x['physical'] if v['relname']==arm)
            assert ref['reltuples']==old and ref['relpages']>0
            assert ref['bytes'] > ref['relpages']*1024*x['block']
            refreshed[arm]=plain_price(arm,x,pl['Total Cost'],n,m)
            plans[arm]=plain_price(arm,x,pl['Total Cost'],N,m)
        by=z['prefix_force_t_by_id']
        assert by['Plan']['Index Name']=='t_by_id'
        price=by['Plan']['Total Cost']
        new=min(a[1] for a in plans.values())
        # Leave room for explain rounding and the planner's one-percent fuzz.
        win=new>1.01*price+.011
        assert (min(a[1]for a in refreshed.values())>1.01*price+.011)==win
        info=(tag,old,N,int(D),j,groups[-1],miss*N,m,idx,plans,price)
        if tag in ('t001744','t002439') or not win:print('case',info)
        # Sorted order ignores the random seed. Aggregate repeats per design.
        key=(x['block'],n,q['distinct'],q['width'],q['extra'],q['vacuum'],q['rpc'])
        native=z['prefix']
        forced=z['prefix_force_'+idx]
        record=dict(tag=tag,key=key,win=win,idx=idx,
                    B=(buffers(target),buffers(by['Plan'])),
                    native=(native['Execution Time']*1000,by['Execution Time']*1000),
                    forced=(forced['Execution Time']*1000,by['Execution Time']*1000),
                    planning=(forced['Planning Time']*1000,by['Planning Time']*1000))
        records.append(record)
    print('population',dict(totals))
    return records


def report(rows):
    print('affected',len(rows),Counter((r['idx'],r['win']) for r in rows))
    chosen=[r for r in rows if r['win']]
    for group in ('record','design'):
        groups=defaultdict(list)
        for row in chosen:
            groups[row['tag'] if group=='record' else row['key']].append(row)
        for name in ('B','native','forced','planning'):
            samples=[(label,*(median(r[name][j] for r in rs) for j in (0,1)))
                     for label,rs in groups.items()]
            sums=[sum(s[j]for s in samples) for j in (1,2)]
            print(group,len(groups),name,sums,
                  'worse',sum(b>a for _,a,b in samples),
                  'largest loss',max((b-a,lab)for lab,a,b in samples))
    for r in rows:
        if r['tag'] in ('t001744','t002439') or not r['win']:print('sample',r)


if __name__=='__main__':
    report(collect())
