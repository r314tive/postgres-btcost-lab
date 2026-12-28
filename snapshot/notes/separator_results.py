"""Client time and mechanism diagnostics. Use original traffic only,
the instrumented session is excluded. No reuse of query timings as training labels.
"""
import separator_wire as s, separator_fill as h
import tid_effect
from statistics import median
from collections import Counter
V=s.V
def totals(data):
    return [round(sum(w[v]for w in data.values()),2)for v in V]
def report(xs,full=True):
    print('population',len(xs),'designs',len(set(r[1]['params']['group'] for r in xs)))
    for mode in s.c.MODES:
        prices=s.table(xs,mode)
        print(mode,totals(prices))
        if not full:continue
        for v in V[1:]:
            print(v,*tid_effect.summarize(prices,xs,'base',v))
        print('vs stride',tid_effect.summarize(prices,xs,'btstride','btsepjump'))
        if len(xs)==28:
            print('equal visibility',totals(s.table([r for r in xs if r[1]['params']['group']!='pack-b8-k26-g232'],mode)))
    if not full:return
    data=s.table(xs)
    for a,b in [('btsepplain','btseproot'),('btsepunit','btseptid'),('btsepunit','btsepjump'),
                ('btstride','btsepjump'),('btseptid','btsepjump')]:
        changes=Counter()
        for tag,x,z,cnt,f in xs:
            for k in range(1,9):
                ua,ub=[f[v,'native',k][0]for v in [a,b]]
                if ua['path']!=ub['path']:changes[ua['path'],ub['path']]+=1
        print(a,b,*tid_effect.summarize(data,xs,a,b),dict(changes))
    for j in (0,1):print('boot',j,totals(s.table(xs,order=j)))
    for v in V:
        opts=[];time=[];hits=[];plan=[];ratios=[];auto=0;plans=[]
        for tag,x,z,cnt,f in xs:
            auto+=sum(cnt[v,'auto',j]*j for j in range(9))
            for k in range(1,9):
                # Apply observed choices to a common matrix, one per executor.
                ex='btstride' if v in ('btstride','btsepjump') else 'base'
                us={a:median(r['us']for r in f[ex,a,k]) for a in x['params']['arms'][1:]}
                u=f[v,'native',k][0]
                act=u['path'];plans.append(act)
                opt=min(us.values())
                opts.append(opt);time.append(us[act]);hits.append(u['b']);plan.append(u['plan_b'])
                ratios.append((us[act]/opt,tag,k,act,min(us,key=us.get)))
        print('choice',v,'generic',auto,'opt',sum(opts),'us',sum(time),'B',sum(hits),'PB',sum(plan),'worst',max(ratios),'paths',dict(Counter(plans)))
    for b in (8,32):
        rows=[r for r in xs if r[1]['params']['block']==b]
        if rows:print('block',b,totals(s.table(rows)))
    for cut in (False,True):
        rows=[r for r in xs if bool(r[1]['params']['cuts'])==cut and r[1]['params']['plate']!='control']
        if rows:print('short',cut,totals(s.table(rows)))
def detailed(xs):
    for tag,x,z,cnt,f in xs:
        q=x['params']
        print(tag,*[round(u,2)for u in s.table([(tag,x,z,cnt,f)])[tag].values()])
        if q['plate']=='control':continue
        print('   ','I base/stride',*[median(u['us']for k in range(1,9)for u in f[v,'i',k])for v in ('base','btstride')],
              'A base',[median(u['us']for u in f['base','a',k])for k in range(1,9)])
def main():
    import sys
    print(V)
    w=list(s.cases());p=list(h.cases())
    report(w[:4],False)
    report(w[4:])
    report(p)
    report(w[4:]+p)
    if '--detail'in sys.argv:detailed(w+p)
if __name__=='__main__':main()
