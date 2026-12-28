"""Frozen NNLS time models. Training inputs and testing inputs are separate."""
import math,json,sys
from pathlib import Path
from statistics import median
from collections import Counter
if __package__:
    from . import clock_train as s
else:
    import clock_train as s
c,t=s.c,s.t
FROZEN=Path(__file__).with_name('clock_weights.json')
FEATURES=['intercept','starts','idx_a','idx_i','plain_a','plain_i','plain_heap',
          'bm_a','bm_i','bm_pages','bm_heap','bm_checks','recheck','seq_pages','seq_rows','returned']
def covariates(x):
    # Planner-only record. Neither observed costs nor actual rows are used here.
    block=x['params']['block']
    data={r['relname']:r for r in x['physical']}
    n=data['t']['reltuples']
    pages=[data[k]['bytes']//(1024*block) for k in ('t','t_a','t_by_id')]
    distinct=next(r['n_distinct'] for r in x['stats']if r['attname']=='tenant_id')
    if distinct<0:distinct=-distinct*n
    quals={}
    for (m,k,a,i,_,_),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
        if i!=0 or a not in ('ba','bi','ai'):continue
        node=doc['Plan']['Plans'][0]
        quals.setdefault((m,k),{})[a]=node['Plan Rows']
    return {(m,k):(n,*pages,max(1,round(distinct)),d['ba'],d['bi'],d['ai'],m*1024//(64 if block==8 else 176))
            for (m,k),d in quals.items()}
def proxy(a,inputs):
    n,T,A,I,D,x,y,z,C=inputs
    ra=a in ('a','ba','ai','ia');ri=a in ('i','bi','ai','ia')
    plain=a in ('a','i');bm=a in ('ba','bi','ai','ia');seq=a=='seq'
    ja=x*ra;ji=y*ri
    def h(q):return -T*math.expm1(-q/T)
    def loss(p):return 0 if p<=C else 1-C/(2*p)
    u,v=h(ja),h(ji)
    pa,pb=loss(u),loss(v)
    # Lossy pages in either input can retain otherwise empty overlaps.
    if ra and ri:
        hp=min(u,v,h(z))
        both=max(hp,u*v/T)
        pages=hp+(both-hp)*(1-(1-pa)*(1-pb))
        p,q= (pa,pb) if a=='ai' else (pb,pa)
        per=ja/max(1,u) if a=='ai'else ji/max(1,v)
        checks=(1-p)*(1-q)*z+both*(p*n/T+(1-p)*q*per)
        recheck=max(0,checks-z)
    else:
        pages=u+v
        checks=ja+ji+(pa+pb)*max(0,pages*n/T-ja-ji)
        recheck=max(0,checks-ja-ji)
    return [1,int(ra)+D*ri,ra*(1+x*A/n),ri*(D+y*I/n),ja*plain,ji*plain,
            (u+D*h(ji/D))*plain,ja*bm,ji*bm,(u+v)*bm,pages*bm,checks*bm,
            recheck*bm,T*seq,n*seq,z]
def observed(a,z):
    row=z[a][0];seq=a=='seq';plain=a in ('a','i');bm=not seq and not plain
    def child(j):
        if seq or j not in a:return 0,0,0
        r=z['b'+j][0]
        # All arms consume the complete index, except short-circuited AND.
        if len(row['ix'])==2 and row['ix'][a.index(j)][2]==0:return 0,0,0
        return r['ix'][0][1],r['ix'][0][0],r['heap']
    x,ia,u=child('a');y,ii,v=child('i')
    count=row['n']+row['recheck']+row['filtered']
    return [1,row['search'],ia,ii,x*plain,y*plain,(row['b']-ia-ii)*plain,x*bm,y*bm,(u+v)*bm,
            row.get('heap',0),count*bm,row['recheck'],row['b']*seq,count*seq,row['n']]
def scenarios(xs):
    for tag,x,z in xs:
        cov=covariates(x)
        for _,_,m,k,d in s.points([(tag,x,z)]):
            prices={a:median(q['us']for q in d[a])for a in c.CTRL}
            est={a:proxy(a,cov[m,k])for a in c.CTRL}
            trace={a:observed(a,d)for a in c.CTRL}
            yield dict(tag=tag,k=k,m=m,cost=prices,plan=est,trace=trace,base=d['native'][0]['path'],
                       B={a:d[a][0]['b']for a in c.CTRL},inputs=cov[m,k])
def train(rows,source):
    # Nonnegative ridge, scaled by elapsed time with a 10 us floor.
    size=len(FEATURES);M=[[0.]*size for _ in range(size)];b=[0.]*size
    for row in rows:
        for a,v in row[source].items():
            y=row['cost'][a];w=1/max(10,y)**2
            for j,u in enumerate(v):
                if u==0:continue
                b[j]+=w*y*u
                for l,q in enumerate(v):M[j][l]+=w*u*q
    for j in range(size):M[j][j]=M[j][j]*1.005+1e-14
    beta=[0.]*size
    for _ in range(5000):
        delta=0
        for j in range(size):
            r=b[j]-sum(v*w for v,w in zip(beta,M[j]))
            value=max(0,beta[j]+r/M[j][j])
            delta=max(delta,abs(value-beta[j])*math.sqrt(M[j][j]))
            beta[j]=value
        if delta<1e-10:break
    else:raise AssertionError('coordinate descent')
    return beta
def fit():
    rows=list(scenarios(s.cases()))
    return dict(features=FEATURES,plan=train(rows,'plan'),trace=train(rows,'trace'),count=len(rows))
def rates():
    return json.loads(FROZEN.read_text(encoding='utf8'))
def price(x,b):return sum(u*v for u,v in zip(x,b,strict=True))
def choose(r,w,rule):
    if rule=='base':return r['base']
    if rule=='oracle':return min(c.CTRL,key=r['cost'].get)
    if rule=='buffers':return min(c.CTRL,key=r['B'].get)
    if rule=='small':return 'a' if r['inputs'][5]<=r['inputs'][6] else 'i'
    src='trace'if rule=='trace'else 'plan'
    beta=w['plan'if rule=='plan'else 'trace']
    return min(c.CTRL,key=lambda a:price(r[src][a],beta))
def stats(rows,w,rule):
    vals=[];paths=Counter()
    for r in rows:
        a=choose(r,w,rule);paths[a]+=1
        elapsed=r['cost'][a];win=min(r['cost'].values())
        vals.append((elapsed,elapsed/win,r))
    bad=max(vals,key=lambda v:v[1]);q=bad[2];n=len(rows)
    print(rule,n,round(sum(v[0]for v in vals),1),round(math.exp(sum(math.log(v[1])for v in vals)/n),4),
          sum(v[1]<=1.1 for v in vals),round(sorted(v[1] for v in vals)[math.ceil(.95*n)-1],2),round(bad[1],2),
          q['tag'],q['m'],q['k'],dict(paths))
def report(rows,w):
    for rule in ['base','small','plan','transfer','trace','buffers','oracle']:
        stats(rows,w,rule)
if __name__=='__main__':
    if '--freeze'in sys.argv:
        with FROZEN.open('x',encoding='utf8',newline='\n')as h:
            json.dump(fit(),h,indent=2);h.write('\n')
    w=rates();assert fit()==w
    print([(a,round(y,6),round(z,6))for a,y,z in zip(FEATURES,w['plan'],w['trace'])])
    report(list(scenarios(s.cases())),w)
