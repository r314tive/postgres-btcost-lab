"""Paired decomposition of mirrored client rounds and cross-check by forced executions.
Run from work/next with python -B notes/heap_attribution.py. Local archive only.
"""
import gzip
import json
import struct
from collections import Counter, defaultdict
from math import comb, ceil
from pathlib import Path
from statistics import median

E = Path(__file__).resolve().parents[1] / 'evidence'
KEYS = range(1,9)
MODES = ('off','read','local','unit','mix')
def load(f):
    with gzip.open(f) as stream:
        return json.load(stream)

def route(p):
    if p['Node Type'] == 'Bitmap Heap Scan':
        assert p['Plans'][0]['Index Name'] == 't_a'
        return 'ba'
    assert p['Node Type'] == 'Index Scan'
    return {'t_a':'a','t_by_id':'i'}[p['Index Name']]

def split(x,y):
    # Shapley allocation over the 8 keys. With each mask, use round i in both
    # arms, and retain the median-of-round-totals estimator.
    def mix(mask):
        return median(sum((y if mask & (1<<j) else x)[i][j]
                          for j in range(8)) for i in range(len(x)))
    f = list(map(mix,range(256)))
    values = [sum((f[s | (1<<j)]-f[s])/(8*comb(7,s.bit_count()))
                  for s in range(256) if not s & (1<<j)) for j in range(8)]
    assert abs(sum(values)-f[-1]+f[0]) < 1e-6
    return values

def observed(path):
    x = load(path)
    q = x['params']
    tag = q['tag']
    y = load(E/('heap_plan-'+tag+'.json.gz'))
    for field in ('tag','block','n','sizes','stage','offsets'):
        assert q[field] == y['params'][field]
    assert y['setup'].startswith(x['setup'].rstrip())
    plan = {}
    times = {}
    force = defaultdict(list)
    t = next(v['relpages'] for v in x['physical'] if v['relname']=='t')
    rho = next(v['correlation'] for v in x['stats'] if v['attname']=='a')
    occ = {}
    for (i,h,a,k),d in zip(x['labels'], x['parts'][0]['plans'],strict=True):
        if h==3 and a=='collect':
            p=d['Plan']
            assert p['extra'][0]==q['n']
            occ={int(v[1:8]):int(n) for v,n in zip(p['vals'],p['extra'][1:],strict=True)}
            freq={int(v[1:8]):struct.unpack('=f',struct.pack('=f',n))[0]
                  for v,n in zip(p['vals'],p['freq'],strict=True)}
        if i<0 or h==3:
            continue
        p = d['Plan']
        if h==2:
            plan[a,k] = (route(p),p['Total Cost'])
        elif k:
            assert p['n']==1
            times[a,k,i,h] = p['ns']/1000
        else:
            assert p == {'C':8,'G':0}
    assert all(plan['off',k]==plan['read',k] for k in KEYS)
    b = next(p for p in y['parts'] if p['v']=='btstride')
    for (a,k,i,c),d in zip(y['labels'],b['plans'],strict=True):
        if not c and i>=0 and a in ('a','ba','i','native'):
            assert (route(d['Plan']) == a if a != 'native' else
                    (route(d['Plan']),d['Plan']['Total Cost']) == plan['off',k])
            if a=='ba':
                assert d['Plan']['Exact Heap Blocks']==occ[k]
                assert d['Plan']['Plans'][0]['Plan Rows']==q['sizes'][k-1]
            force[a,k].append(d['Execution Time']*1000)
    assert all(len(v)==5 for v in force.values())
    rr = {a:[[sum(times[a,k,i,h] for h in (0,1))/2 for k in KEYS]
             for i in range(q['runs'])] for a in MODES}
    costs = {a:median(map(sum,v)) for a,v in rr.items()}
    w={}
    at_high=set()
    for k,m in enumerate(q['sizes'],1):
        hi=min(t,ceil(2*t*m/(2*t+m)))
        assert round(freq[k]*q['n'])==m
        lo=ceil(t*freq[k])
        if occ[k]>=hi:
            at_high.add(k)
        w[k]=max(0,min(1,(hi-occ[k])/(hi-lo)))
    # An offline proxy only: same key order, same round, synthesize new branch.
    arm={k:('off' if q['sizes'][k-1]>t else 'local' if w[k]>rho*rho else 'read') for k in KEYS}
    costs['proxy']=median(sum(rr[arm[k]][i][k-1] for k in KEYS) for i in range(q['runs']))
    items = []
    for left,right in [('off','read'),('read','local'),('unit','mix')]:
        for k,share in enumerate(split(rr[left],rr[right]),1):
            old = plan[left,k][0]
            new = plan[right,k][0]
            pay = median(force[new,k])-median(force[old,k])
            delta = [v[k-1]-u[k-1] for u,v in zip(rr[left],rr[right])]
            if left=='read' and old!=new:
                assert (w[k]>rho*rho)==(new=='a')
            items.append((left,old,new,tag,k,share,pay,median(delta),
                          sum(d>0 for d in delta),k in at_high,arm[k]))
    return q,costs,items

def report(xs):
    print(len(xs),'loads, us', {a:round(sum(r[1][a] for r in xs),3) for a in MODES+('proxy',)})
    for left in ('off','read','unit'):
        rr = [item for _,_,items in xs for item in items if item[0]==left]
        groups = defaultdict(list)
        for row in rr:
            a,b = row[1:3]
            groups['same' if a==b else a+'>'+b].append(row)
        print('from',left,'rows, allocated client, forced and paired median deltas')
        for key,rows in sorted(groups.items()):
            print(key,len(rows),*[round(sum(r[j]for r in rows),2)for j in (5,6,7)],
                  'slower pairs',sum(r[8] for r in rows),
                  'slower forced',sum(r[6]>0 for r in rows),
                  'obs>=hi',sum(r[9]for r in rows))
        if left in ('unit','read'):
            for key,rows in groups.items():
                if key=='same':continue
                print(key,'share by key', [round(sum(r[5] for r in rows if r[4]==k),1)
                                            for k in KEYS])
        if left=='read':
            diff=[r for r in rr if r[1]!=r[2]]
            proxy=[r for r in diff if r[10]=='local']
            print('proxy changes, forced us',len(proxy),sum(r[6]for r in proxy))
            print('changes by key',[(k,len(v),round(sum(r[5]for r in v),1))
                  for k in KEYS if (v:=[r for r in diff if r[4]==k])])
            for sign in (-1,1):
                for _,a,b,tag,k,part,forced,d,n,*_ in sorted(diff,key=lambda r:sign*r[5])[:4]:
                    print(tag,k,a,b,round(part,2),round(forced,2),round(d,2),n)
if __name__ == '__main__':
    xs=[observed(f) for f in sorted(E.glob('heap_local-*.json.gz'))]
    assert len(xs)==30
    report([r for r in xs if r[0]['stage']!='witness'])
