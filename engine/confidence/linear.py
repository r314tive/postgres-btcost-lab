"""Cost-based experiment. Fit on 36 training histories, calibrate on 18 others."""
import json,statistics as st,math,random
from pathlib import Path
from evidence import require
def train(model):
    rng=random.Random(310721)
    train=[]
    calibration=[]
    for group in model['groups']:
        if group['col']>=2:continue
        samples=list(group['items'])
        require(len(samples)==9,'support')
        rng.shuffle(samples)
        train+=samples[:6]
        calibration+=samples[6:]
    def value(r):return r['native']-r['pilot']
    a,b,c=[st.mean(f(r) for r in train) for f in (lambda r:r['u'],lambda r:r['v'],value)]
    centered=[(r['u']-a,r['v']-b,value(r)-c) for r in train]
    xx,yy,xy,xz,yz=[sum(k[i]*k[j] for k in centered) for i,j in [(0,0),(1,1),(0,1),(0,2),(1,2)]]
    det=xx*yy-xy*xy
    alpha=(yy*xz-xy*yz)/det
    beta=(xx*yz-xy*xz)/det
    gamma=c-alpha*a-beta*b
    require(alpha>0>beta and gamma<0,'unexpected fitted signs')
    vals=sorted(gamma+alpha*r['u']+beta*r['v']-value(r) for r in calibration)
    # 80% one-sided empirical correction for a designed (non-iid) grid.
    rank=math.ceil(0.8*(len(vals)+1))
    correction=max(0,vals[rank-1])
    require(len(train)==36 and len(calibration)==18,'split')
    return dict(train=[r['case'] for r in train],calibration=[r['case'] for r in calibration],
        intercept=gamma,alpha=alpha,beta=beta,rank=rank,overestimates=vals,correction=correction,
        coefficient_ps=[round(x*1e6) for x in (gamma-correction,alpha,beta)])
def lower(m,u,v):
    c,a,b=m['coefficient_ps']
    return c+a*u+b*v
def admit(m,u,v):return u>=384 and 1<=v<=128 and lower(m,u,v)>0
def header(m):
    c,a,b=m['coefficient_ps']
    return f"""/* Fit and calibration use ktrain only. Profit and costs in picoseconds. */
#define K_THRESHOLD 6000
static inline int64
k_net_lower(int u, int v)
{{
	return INT64CONST({a}) * u - INT64CONST({-b}) * v - INT64CONST({-c});
}}
static inline bool
k_worth_probe(int u)
{{
	return u >= 384 && k_net_lower(u, 1) > 0;
}}
static inline int
k_score(int u, int v)
{{
	return (u >= 384 && v > 0 && v <= 128 && k_net_lower(u, v) > 0) ? 10000 : 0;
}}
"""
if __name__=='__main__':
    data=train(json.loads(Path('model.json').read_bytes()))
    Path('linear.h').write_bytes(header(data).encode())
    Path('linear.json').write_bytes((json.dumps(data,indent=1)+'\n').encode())
    print(header(data))
    print(data['intercept'],data['alpha'],data['beta'],data['correction'])
