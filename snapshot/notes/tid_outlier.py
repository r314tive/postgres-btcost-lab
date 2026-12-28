"""Offline: python -B notes/tid_outlier.py. All times in microseconds."""
from collections import defaultdict, Counter
import gzip, json
from pathlib import Path
from statistics import median as med
from math import comb
E=Path(__file__).resolve().parents[1]/'evidence'
TARGET='twin-b32-n40960-cluster'
SELECT=(TARGET,'twin-b32-n40960-spread','fresh-b32-g115-k343','fresh-b32-g2102-k21')
BINS=('btstride','btheap')
MODES=('force_custom_plan','auto','force_generic_plan')
K=range(1,9)
def get(f,tag):
    with gzip.open(E/f'heap_{f}-{tag}.json.gz') as src:
        return json.load(src)
def path(p):
    if p['Node Type']=='Bitmap Heap Scan':
        assert p['Plans'][0]['Index Name']=='t_a'
        return 'ba'
    return {'t_a':'a','t_by_id':'i'}[p['Index Name']]
def load(tag):
    x=get('wire',tag)
    order=x['params']['order']
    assert len(order)==8 and len(set(order[:4]))==4
    assert order==order[::-1] and [p['v']for p in x['parts']]==order
    w={}; counters=Counter(); pos={}
    for j,b in enumerate(x['parts']):
        v=b['v'];h=int(j>=4)
        for (i,m,k),d in zip(x['labels'],b['plans'],strict=True):
            p=d['Plan']
            if i<0:continue
            if k:
                assert p['n']==1 and p['ns']>0 and (v,m,h,i,k) not in w
                w[v,m,h,i,k]=p['ns']/1000
                pos.setdefault((i,m),[])
                if j==0:pos[i,m].append(k)
            else:
                assert p['C']+p['G']==8
                counters[v,m,p['G']]+=1
    assert all(pos[i,m]==pos[i,MODES[0]] and sorted(pos[i,m])==list(K)
               for i in range(9)for m in MODES)
    for v in BINS:
        assert counters[v,MODES[0],0]==18 and counters[v,MODES[-1],8]==18
    return x,w,counters,pos
def series(d,v,m,hs=(0,1),keys=K):
    return [sum(d[v,m,h,i,k] for k in keys)for h in hs for i in range(9)]
def pct(a,b):
    return round(100*(b/a-1),2)
def contrast(d,vs,m,verbose=False):
    a,b=(series(d,v,m) for v in vs)
    print(m,[round(med(x),2)for x in (a,b)],pct(med(a),med(b)),
          'halves',*[([round(med(x[j:j+9]),2)for x in (a,b)],
                       pct(med(a[j:j+9]),med(b[j:j+9])))for j in (0,9)],
          'paired median',round(med(y-x for x,y in zip(a,b)),2),
          'slower',sum(x<y for x,y in zip(a,b)))
    if verbose:
        print('round totals',*[list(map(round,z)) for z in (a,b)])
        print('first 1,2,3 omitted',*[pct(*[med([v for j,v in enumerate(d)if j%9>=n])for d in (a,b)])for n in (1,2,3)])
def audit(tag):
    x,w,counters,pos=load(tag)
    y=get('plan',tag); z=get('pair',tag)
    assert x['setup']==z['setup'] and y['setup'].startswith(x['setup'].rstrip())
    assert all(x['patches'][v]==y['patches'][v] and x['bins'][v]==y['bins'][v]for v in BINS)
    assert x['stats']==y['stats']==z['stats']
    assert x['params']['client']==z['params']['client']
    print(tag,x['params']['order'][:4])
    for m in MODES:contrast(w,BINS,m,tag==TARGET)
    print('auto generic counts',[(v,g,n)for (v,m,g),n in counters.items()if v in BINS and m=='auto'])
    # Same binary diagnostic.
    p={}; ctrl={}; forced=defaultdict(list); planning=defaultdict(list)
    seq=defaultdict(list); visits=defaultdict(list)
    for (i,h,a,k),d in zip(z['labels'],z['parts'][0]['plans'],strict=True):
        if i<0 or a not in ('off','unit'):continue
        if h==2:
            ctrl[a,k]=(path(d['Plan']),d['Plan']['Total Cost'])
        elif k:
            assert d['Plan']['n']==1
            p[a,'diag',h,i,k]=d['Plan']['ns']/1000
            seq[a,h,i].append(k)
            if k==1:visits[i,h].append(a)
        else:assert d['Plan']=={'C':8,'G':0}
    ab=('off','unit')
    for i in range(9):
        assert visits[i,0]==visits[i,1][::-1]
        assert len({tuple(seq[a,h,i])for a in ab for h in (0,1)})==1
    m=[med((a+b)/2 for a,b in zip(series(p,v,'diag',(0,)),series(p,v,'diag',(1,))))for v in ab]
    print('diag mirrored', [round(r,2)for r in m],pct(*m))
    contrast(p,ab,'diag')
    for b in y['parts']:
        v=b['v']
        if v not in BINS: continue
        for (a,k,i,c),d in zip(y['labels'],b['plans'],strict=True):
            if i<0 or c:continue
            if a=='native':
                mode=ab[BINS.index(v)]
                assert ctrl[mode,k]==(path(d['Plan']),d['Plan']['Total Cost'])
                planning[v,k].append(d['Planning Time']*1000)
            forced[v,k,a].append(d['Execution Time']*1000)
    print('plans',*[','.join(ctrl[a,k][0]for k in K)for a in ab])
    if tag==TARGET:
        print('control costs',*[ [ctrl[a,k][1] for k in K] for a in ab ])
    for k in K:
        r,s=[ctrl[a,k][0]for a in ab]
        if tag!=TARGET and r==s:continue
        assert all(len(forced[v,k,t])==5 for v in BINS for t in (r,s,'native'))
        def delt(data,vs,mode):
            return round(med(data[vs[1],mode,h,i,k]-data[vs[0],mode,h,i,k]
                         for h in (0,1)for i in range(9)),2)
        print(k,r,s,'forced delta',*[round(med(forced[v,k,s])-med(forced[v,k,r]))for v in BINS],
              'exec',*[round(med(forced[v,k,'native']))for v in BINS],
              'plan',*[round(med(planning[v,k]))for v in BINS],
              'client delta',*[delt(w,BINS,m) for m in MODES],delt(p,ab,'diag'))
    if tag==TARGET:
        bykey(p,ab,'diag',True)
        print('native plan order',y['params']['order'])
        for v in BINS:
            ex=[sum(forced[v,k,'native'][i]for k in K) for i in range(5)]
            pl=[sum(planning[v,k][i]for k in K)for i in range(5)]
            print(v,'native times',ex,pl,[e+l for e,l in zip(ex,pl)])
    return x,w,p,pos,ctrl,forced
def allocate(rows0,rows1):
    values=[med(sum(row[j] if mask&(1<<j) else old[j] for j in range(8)) for old,row in zip(rows0,rows1))
            for mask in range(256)]
    result=[sum((values[s|(1<<j)]-values[s])/(8*comb(7,s.bit_count()))
                for s in range(256)if not s&(1<<j)) for j in range(8)]
    assert abs(sum(result)-values[-1]+values[0])<1e-6
    return result

def bykey(d,vs,m,paired=False):
    a,b=([ [d[v,m,h,i,k] for k in K]for h in (0,1)for i in range(9)]for v in vs)
    if paired:
        def mirror(x):
            return [[(y+z)/2 for y,z in zip(p,q)]for p,q in zip(x,x[9:])]
        a,b=mirror(a),mirror(b)
    alloc=allocate(a,b)
    print(m,'alloc', [round(r,2)for r in alloc],round(sum(alloc[:5]),2),round(sum(alloc[5:]),2))
    print('key medians',*[list(round(med(col),2)for col in zip(*z))for z in (a,b)])
    print('slower per key', [sum(y[j]>x[j]for y,x in zip(b,a))for j in range(8)])
    u,v=[med(t for row in z for t in row)for z in (a,b)]
    print('call median',round(u,2),round(v,2),pct(u,v))
    for group in (range(5),range(5,8)):
        u,v=([sum(row[j]for j in group)for row in z]for z in (a,b))
        print('keys',group.start+1,'-',group.stop,'times',round(med(u),2),round(med(v),2),
              'ratio',pct(med(u),med(v)),'slow',sum(x<y for x,y in zip(u,v)))
def positions(tag):
    x,w,c,pos=load(tag)
    for m in MODES:
        bykey(w,BINS,m)
        a,b=[series(w,v,m)for v in BINS]
        loo=[pct(med(a[:i]+a[i+1:]),med(b[:i]+b[i+1:]))for i in range(18)]
        print('drop one matched round',min(loo),max(loo),
              'mean per call',round(sum(a)/144,2),round(sum(b)/144,2),
              'mean change',pct(sum(a),sum(b)))
        print('sum of key medians',*[round(sum(med(series(w,v,m,keys=[k]))for k in K),2)for v in BINS])
        for h in (0,1):
            u,v=([[w[b,m,h,i,k]for k in pos[i,m]]for i in range(9)]for b in BINS)
            print('half',h,'median per-position delta',[round(med(v[i][j]-u[i][j] for i in range(9)),1) for j in range(8)])
        for ix in [0,1]:
            a,b=([sum(w[v,m,h,i,k] for k in (pos[i,m][:1] if ix==0 else pos[i,m][1:]))for h in (0,1)for i in range(9)]for v in BINS)
            print('first'if not ix else'rest',round(med(a),2),round(med(b),2),pct(med(a),med(b)))
    # Negative control. This checks sensitivity, it does not identify a causal effect.
    for hs in ((0,),(1,),(0,1)):
        a,b,g,h=[series(w,v,m,hs)for m in (MODES[0],MODES[2]) for v in BINS]
        print('custom relative to generic, halves',hs,
              'ratio of medians (%)',round(100*(med(b)*med(g)/(med(a)*med(h))-1),2),
              'diff of medians (us)',round((med(b)-med(a))-(med(h)-med(g)),2),
              'median paired diff (us)',round(med((j-i)-(l-k)for i,j,k,l in zip(a,b,g,h)),2),
              'median paired ratio (%)',round(100*(med(j*k/(i*l)for i,j,k,l in zip(a,b,g,h))-1),2))
    for j,b in enumerate(x['params']['order']):
        print(j+1,b,[round(med(series(w,b,m,(int(j>=4),))),1)for m in MODES])
def groups():
    tbl=[]
    for f in sorted(E.glob('heap_wire-*.json.gz')):
        tag=f.name.removeprefix('heap_wire-').removesuffix('.json.gz')
        x,w,c,pos=load(tag)
        if x['params']['stage']=='witness': continue
        prices={m:[med(series(w,v,m))for v in BINS] for m in MODES}
        tbl.append((tag,x['params']['block'],prices))
    assert len(tbl)==28
    for block in (32,0):
        subset=[(tag,p)for tag,b,p in tbl if not block or b==block]
        print('block',block,len(subset))
        for mode in MODES:
            sums=[sum(p[mode][j]for _,p in subset)for j in range(2)]
            other=[sum(p[mode][j]for tag,p in subset if tag!=TARGET) for j in range(2)]
            print(mode, [round(x,2)for x in sums],pct(*sums),'w/o target',pct(*other),
                  'max',max((pct(*p[mode]),tag)for tag,p in subset))

if __name__=='__main__':
    groups()
    for tag in SELECT:
        audit(tag)
    positions(TARGET)
