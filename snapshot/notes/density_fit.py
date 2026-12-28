"""Training using the development set only. Time units are microseconds.
The comparator includes a 4-unit proxy for fetching one visible heap tuple.
"""
from statistics import median
if __package__:from . import quota_result as v,density_scan as d
else:import quota_result as v,density_scan as d
def train():
    obs={t:d.shape(x)for t,x,z in d.cases()}
    rr=[(t,k,obs[t][1],z['base',k,'native'][0]['cost'],median(u['us']for u in z['base',k,'native']),median(u['us']for u in z['base',k,'i']))for t,x,z in v.cases()if t in obs and 2*obs[t][1]<=obs[t][0] and obs[t][3]==0 for k in range(1,9)if z['base',k,'native'][0]['path']!='i']
    def score(a,b):
        sel=[(i if cost>(a+b*g+4)else base,base)for t,k,g,cost,base,i in rr]
        return max(s/base for s,base in sel),sum(s for s,base in sel),a,b
    return (len(rr),sum(u[-2]for u in rr),sum(min(u[-2:])for u in rr),
            min(score(a,b)for a in range(0,321,32)for b in range(0,13,2)))
if __name__=='__main__':print(train())
