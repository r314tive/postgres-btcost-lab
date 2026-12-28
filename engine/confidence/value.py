"""Price the extra observation on the matched pair, holding scenario costs fixed."""
from pathlib import Path
import json,sys
def analyze(rows):
    x={r['case']:r['variants'] for r in rows if r['stage']=='kpair' and r['key']==7}
    if not x:return {}
    same=['u','v','score']
    features={k:[x[c]['kgate'][k] for c in ('single','multiple')] for k in same}
    def values(field):
        data={b:[x[c][b][field] for c in ('single','multiple')] for b in ('native','kgate','kguard','klease','kproof')}
        u,v,w=data['native'],data['klease'],data['kproof']
        edge=[u[0]-v[0],u[1]-v[1]]
        oracle=[min(a,b) for a,b in zip(u,v)]
        def avg(z):return sum(z)/2
        def beats(a,b):
            # For which p does the weighted time of a strictly beat b?
            lo,hi=a[0]-b[0],a[1]-b[1]
            if lo<0 and hi<0:return [0,1]
            if lo>=0 and hi>=0:return None
            cross=lo/(lo-hi)
            return [0,cross] if lo<0 else [cross,1]
        a,b=beats(w,u),beats(w,v)
        compete=None
        if a and b:
            l,r=max(a[0],b[0]),min(a[1],b[1])
            if l<r:compete=[l,r]
        minimax=None
        if edge[0]>0>edge[1]:
            left,right=edge[0],-edge[1]
            t=left/(left+right)
            minimax=dict(loss_u=left,loss_v=right,
               fixed_regret=min(left,right),probability_v=t,
               randomized_regret=left*right/(left+right),
               observed_proof_excess=max(y-o for y,o in zip(w,oracle)))
        return dict(minimax=minimax,costs=data,mean={k:avg(y) for k,y in data.items()},oracle=avg(oracle),
            gross_value=min(avg(u),avg(v))-avg(oracle),net_value=min(avg(u),avg(v))-avg(w),
            residual=avg(w)-avg(oracle),lease_beats_native=beats(v,u),proof_beats_both=compete)
    return dict(features=features,identical=all(a==b for a,b in features.values()),
                warm=values('us'),new_plan=values('once'),first_buffers=values('buffers'))
def write(folder):
    folder=Path(folder)
    data=analyze(json.loads((folder/'measurements.json').read_bytes()))
    if data:
        (folder/'value.json').write_bytes((json.dumps(data,indent=1)+'\n').encode())
    return data
if __name__=='__main__':print(write(sys.argv[1]))
