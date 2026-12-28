"""Every row is a table and a plan_cache_mode. Enumerate the finite
candidate set. Observed time, no inference about arbitrary workloads."""
from statistics import median
import separator_fill as h, separator_wire as s
def panel(rows,boot=None):
    out={}
    for mode in s.c.MODES:
        for tag,w in s.table(rows,mode,order=boot).items():out[tag,mode]=w
    return out
def scores(data):
    names=s.V
    summary={}
    floor=sum(min(w.values())for w in data.values())
    for v in names:
        us=sum(w[v]for w in data.values())
        worst=max((w[v]/min(w.values()),k)for k,w in data.items())
        vsstock=max((w[v]/w['base'],k)for k,w in data.items())
        avg=sum(w[v]/min(w.values())for w in data.values())/len(data)
        summary[v]=(us,avg,worst,vsstock)
    return floor,summary
def report(xs):
    print('size',len(xs))
    data=panel(xs);floor,summary=scores(data)
    print('switch per row lower envelope',round(floor,2))
    for v,(us,avg,worst,stock)in summary.items():
        print(v,round(us,2),round(avg,4),round(worst[0],4),worst[1],round(stock[0],4),stock[1])
    for boot in [None,0,1]:
        out=scores(panel(xs,boot))[1]
        print('boot',boot,'min sum / min max',min((r[0],v)for v,r in out.items()),min((r[2][0],v)for v,r in out.items()))
    groups=set(x['params']['group']for _,x,*_ in xs)
    for j in (0,2):
        def choose(rows):
            out=scores(rows)[1]
            return min((v for v in out),key=lambda v:out[v][j]if j==0 else out[v][j][0])
        best=choose(data);loss=0;wins=0
        for g in groups:
            tags={t for t,x,*_ in xs if x['params']['group']==g}
            winner=choose({k:w for k,w in data.items() if k[0]not in tags})
            wins+=winner==best
            loss+=sum(w[winner]for k,w in data.items() if k[0]in tags)
        print('omitted groups / winner retained / sum',len(groups),best,wins,round(loss,2))
if __name__=='__main__':
    a=list(s.cases())[4:];b=list(h.cases())
    report(a+b)
    report(a)
    report(b)
