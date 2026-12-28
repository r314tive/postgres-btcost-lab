"""Report medians by table. Drop an entire logical instance for sensitivity."""
from statistics import median
from collections import Counter
if __package__:from . import stride_wire as w
else:import stride_wire as w
u=w.u
v=w.NAMES
def sections(xs):
    groups={'new':[],'short':[],'s8':[],'s32':[],'mixed':[],'mix':[],'cluster':[],'anchor':[]}
    for r in xs:
        q=r[1]['params']
        section=w.group(q)
        groups[section].append(r)
        if section=='anchor':continue
        groups['new'].append(r)
        groups['s'+str(q['block'])if section=='short'else'mixed'].append(r)
    return groups
def logical(t):return t.rsplit('-',1)[0] if t.startswith('mixed-')else t
def sensitivity(xs,mode,base,patch):
    x=u.table(xs,mode,names=v)
    orders=[u.compare(u.table(xs,mode,k,names=v),base,patch)[2] for k in (0,1)]
    by=[u.compare({t:r for t,r in x.items()if logical(t)!=key},base,patch)[2]for key in set(map(logical,x))]
    return *u.compare(x,base,patch),orders,(min(by),max(by))
def report(xs):
    for group,rr in sections(xs).items():
        if not rr:continue
        for mode in u.MODES:
            costs=u.table(rr,mode,names=v)
            print(group,mode,[round(sum(r[i]for r in costs.values()),2)for i in v],u.compare(costs,v[2],v[4])[2])
    fresh=sections(xs)['new']
    print('auto generics', [(i,sum(k*c[i,'auto',k]for t,x,z,c in fresh for k in range(9)))for i in v])
    for mode in ('force_custom_plan','auto'):
        for base,patch in [(0,4),(1,4),(2,4),(3,4),(2,3)]:
            print(mode,v[base],v[patch],sensitivity(fresh,mode,v[base],v[patch]))
    costs=u.table(fresh,'force_custom_plan',names=v)
    for t,r in costs.items():print(t,' '.join(str(round(r[i],1))for i in v))
if __name__=='__main__':report(list(w.cases()))
