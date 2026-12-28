"""Inspect disaggregated costs, compare page-count forecasts and the
lower envelope for total microseconds plus kappa times logical accesses.
No representative prior over tables is claimed.
"""
from collections import Counter
import budget_results as s
import budget_paths as p
from statistics import median
def short(q):
    n=q['p']['n'];unit,a=(3,4)if q['block']==8 else(13,2)
    order=sorted(((j*n//m if q['placement']=='stripe'else 0),key,j)
                 for key,m,_ in p.fresh.groups(q)for j in range(1,m+1))
    def blocks(key,limit):
        ids=[j//unit for j,(_,k,_)in enumerate(order,n//4)if k==key]
        return a+len(set(ids[:limit]))
    return dict(empty=a,single=a+1,pair=blocks('pair',2),edge2=blocks('edge',2),edge=blocks('edge',None))
def geometry(plans):
    ok=0
    for tag,x,d in plans:
        q=x['params']
        if q['plate']!='budget':continue
        model=short(q)
        r=d['base','custom','q2',0]
        u=d['base','custom','native',0]
        price=[z['before']for z in r[:4]]+[u[3]['b']]
        assert price==list(model.values()),(tag,model,price)
        ok+=len(price)
        print(tag,price,'pair',r[2]['b'],'R',round(r[2]['b']/price[2],4))
    assert ok==50
    print('geometry matched',ok)
def envelope(points):
    out=[]
    for arm,(b,t) in points.items():
        low=0.;high=float('inf')
        for other,(B,T)in points.items():
            if b==B:
                if t>T:high=-1.
            elif b<B:low=max(low,(t-T)/(B-b))
            else:high=min(high,(T-t)/(b-B))
        if high>low:out.append((low,high,arm))
    return sorted(out)
def prices(rows,plate='budget',v='base',mode='auto',which='us'):
    bs=s.summary(s.matrix(rows,plate,v,mode,'B'))
    ts=s.summary(s.matrix(rows,plate,v,mode,which))
    data={a:(bs[a]['total'],ts[a]['total'])for a in p.ARMS}
    return data,envelope(data)
def report(rows,plans):
    for mode in p.MODES:
        for j in ('us','us0','us1'):
            data,curve=prices(rows,mode=mode,which=j)
            print(mode,j,[(round(low,4),k)for low,high,k in curve])
        for a in ('q2','q8','q32','q128','adaptive'):
            r=max((z['b']/min(d['base',mode,b,0][j]['b']for b in p.ARMS),tag,z['key'],z['b'])
                  for tag,x,d in plans if x['params']['plate']=='budget'
                  for j,z in enumerate(d['base',mode,a,0]))
            print(mode,a,'max R per call',r)
    for k in ('native','id','adaptive','q2','q8','q32','q128'):
        subset=[r for r in rows if r['plate']=='budget'and r['mode']=='auto'and r['v']=='base'and r['arm']==k]
        print(k,'generic count, planning and execution',*[round(sum(r[i]for r in subset),4)for i in ('G','planning','exe')])
    for key in ('id','q8','q32'):
        for j in ('us','us0','us1'):
            m=s.matrix(rows,'budget','base','auto',j);u=s.summary(m)
            print(key,j,'wins',u[key]['improve'],'max ratio to native',round(u[key]['delta'],4),
                  u[key]['loss'],'savings',round(100*(1-u[key]['total']/u['native']['total']),4))
if __name__=='__main__':
    plans=list(p.cases())
    geometry(plans)
    report(list(s.raw(plans,s.wire.cases())),plans)
