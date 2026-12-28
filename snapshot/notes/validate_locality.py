"""Audit measured U, V, Seq decisions, witnesses and common support."""
from fractions import Fraction as F
import sys
import tenant,crossover,spreadtenant,frontier,tenant_cost,budgets
def summarize(prefix,names,gen,render,earlier=None):
    rows=[]
    saturated=[]
    for tag,rec,z in tenant.cases(names,prefix,gen,render):
        if earlier is not None:
            old=tenant.load(earlier,tag)
            for k in ('block','params','physical','stats','proof','setup','probe','pin'):
                assert rec[k]==old[k],(tag,k)
            for v in set(rec['order'])&set(old['order']):
                assert rec['counters'][v]==old['counters'][v],(tag,v)
            zo=tenant.score(old)
            assert all(z[q]['cap']['forced']==zo[q]['cap']['forced'] for q in z)
        w,best,j,choices=frontier.evaluate(z)
        assert all(len(set(paths))==1 for val,paths in choices.values()),tag
        rows.append((tag,j,choices))
        c=rec['counters']['cap']
        x=c['n_tup_newpage_upd']
        if x==c['n_tup_upd']-c['n_tup_hot_upd']:
            saturated.append((w['u'],tag))
        if '--detail' in sys.argv:
            print(tag,x,rec['physical'][2]['relpages'],*[list(z[k]['cap']['forced'].values()) for k in z],
                str(j),best,*[choices[v][1][0] for v in names])
    print(prefix,len(rows),'best common',max((j,t) for t,j,_ in rows),'saturated',len(saturated),
          'saturated forced U max R',max(saturated,default=None))
    for v in names:
        a=[(variants[v][0],tag) for tag,j,variants in rows]
        ratios=[(variants[v][0]/j,tag) for tag,j,variants in rows]
        print(v,'max R',max(a),'ratio to best common',max(ratios),'optimal on',sum(r==1 for r,t in ratios))
    assert len(rows)==len(list(gen()))
    return rows
if __name__=='__main__':
    tests=[('tenant-',tenant.NAMES,tenant.jobs,tenant.render,None),
           ('occ-',spreadtenant.NAMES,tenant.jobs,tenant.render,'tenant-'),
           ('spreadtenant-',spreadtenant.NAMES,spreadtenant.jobs,spreadtenant.render,None),
           ('cross-',crossover.NAMES,crossover.jobs,crossover.render,None),
           ('guard-',crossover.NAMES,spreadtenant.jobs,spreadtenant.render,'spreadtenant-'),
           ('guard-tenant-',crossover.NAMES,tenant.jobs,tenant.render,'tenant-')]
    for test in tests:
        rows=summarize(*test)
        assert tenant_cost.audit(test[0])==len(rows)
    budgets.audit(spreadtenant.NAMES,'occ-budget-')
