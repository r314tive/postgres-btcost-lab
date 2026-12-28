"""Client-side validation of the two AM shortcuts and their composition.
Same SQL. Use lab.path=0 in auto, and 2 (forced ordinary I) in both other modes.
"""
import random,sys,inspect
from collections import Counter,defaultdict
from statistics import median
if __package__:from . import jointleaf_jump as j,jointleaf_mix as m
else:import jointleaf_jump as j,jointleaf_mix as m
NAMES=j.MEASURE
t=j.t
w=m.w
u=m.u
def jobs():
    for tag,q in j.stream():yield tag,u.params(q,NAMES,9,'forceI')
    for tag,q in m.edge.stream():yield tag,u.params(dict(q,offsets=[0]*8),NAMES,9,'forceI')
def render(q):
    _,probe,labels=u.pr.render(dict(q,layout='fan'))
    if q['stage']=='jump':
        load=j.r.fixture(q)
        probe=j.r.keys(q,probe)
    else:load=m.edge.fixture(q)
    lines=["LOAD '$libdir/bt_bitmap';"]
    for line in probe.splitlines():
        if line.startswith('SET LOCAL plan_cache_mode'):
            lines.append('SET LOCAL lab.path='+('0;' if line.endswith('=auto;')else '2;'))
        if line=='#':lines.append('SET LOCAL lab.path=0;')
        lines.append(line)
    return load,'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in t.cases('jointleaf_speed',jobs,render):
        z=defaultdict(list);cnt=Counter()
        for b,part in enumerate(x['parts']):
            for (i,mode,k),doc in zip(x['labels'],part['plans'],strict=True):
                a=doc['Plan']
                if not k:
                    assert a['C']+a['G']==8 and (a['C']==8 if mode=='force_custom_plan'else a['G']==8 if mode=='force_generic_plan'else a['C']>=5)
                    if i>=0:cnt[part['v'],mode,a['G']]+=1
                else:
                    assert a['n']==1 and a['ns']>0
                    if i>=0:z[part['v'],mode,b//len(NAMES),i].append(dict(k=k,pe=a['ns']/1000))
        assert len(z)==len(NAMES)*3*2*x['params']['runs'] and all(len(rr)==8 for rr in z.values())
        for k in range(9):assert len({cnt[v,'auto',k]for v in NAMES})==1
        yield tag,x,z,cnt
def report(xs):
    for stage in ['jump','edges']:
        for mode in u.MODES:
            a=u.table([r for r in xs if r[1]['params']['stage']==stage],mode,names=NAMES)
            print(stage,mode,[round(sum(s[v]for s in a.values()),1)for v in NAMES],u.compare(a,'btleafline','btleafdual')[2:5])
    for tag,x,z,_ in xs:
        if x['params'].get('per')!=x['params'].get('L',0)+1:continue
        for k in [7,8]:
            print(tag,k,[round(median(next(u['pe']for u in rr if u['k']==k)for (v1,m,b,i),rr in z.items()if v==v1 and m=='force_generic_plan' and rr[0]['k']!=k),1)for v in NAMES])
if __name__=='__main__':
    if '--guest'in sys.argv:
        exec(inspect.getsource(w.prev.guest),globals());guest()
    else:report(list(cases()))
