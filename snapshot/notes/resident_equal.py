"""Counterexample for the targeted and untargeted policies together.
Protect the observed addresses from a pilot, then relocate a fixed number of holes.
"""
from collections import defaultdict
import sys,random
if __package__:
    from . import resident_core as r,cache_duel as d
else:import resident_core as r,cache_duel as d
c=r.c
NAMES=r.NAMES
KEEP={8:[0,87,102,283,332,368,373,435,727,767,782,812,819,877,1092,1093,1184,1252,1314,1374,1402,1417,1526,1560],
      10:[0,9,18,28,87,102,283,332,373,767,782,812,819,877,1184,1314,1374,1417,1526,1594,1624,1637,1645,1658]}
def jobs():
    for tag,q in d.jobs():
        if q['case'] in KEEP:
            yield tag,r.params(dict(q,suite='insensitive',protect=KEEP[q['case']],reps=15))
def render(q):
    before=c.MODES
    try:
        c.MODES=r.MODES
        load,probe,labels=d.render(q)
    finally:c.MODES=before
    chunks=[line for line in probe.splitlines() if 'lab_sample()::json' not in line]
    # Use the same masks and order as in cache_duel; record observations for each call.
    probe='\n'.join(chunks)+'\n'
    old="substr(:'fixed',j,1) AS protect"
    change="((j-1) = ANY(ARRAY"+str(q['protect'])+"))::int::text AS protect"
    assert probe.count(old)==1
    probe=probe.replace(old,change)
    marker=c.s.c.pt.ld.EXPLAIN
    new=[];i=0
    labs=labels[:2];queries=[l for l in labels[2:]if l[3]!='sample']
    for ln in probe.splitlines():
        new.append(ln)
        if ln.startswith(marker):
            lab=queries[i];i+=1
            labs.append(lab)
            if r.MODES[lab[1]]>=11:
                new+=['SET LOCAL lab.path=0;', "SELECT json_build_array(json_build_object('Plan',lab_sample()::json));",
                      f"SET LOCAL lab.path={r.MODES[lab[1]]};"]
                labs.append(lab+['sample'])
    assert i==len(queries)
    return load.replace('bt_resident','bt_aware'),('\n'.join(new)+'\n').replace('bt_resident','bt_aware'),labs
def cases():
    pilot={x['params']['case']:{j for a in ('edges','both','guard') for j,h in z['empty','fixed',a][0]['trace']['samples'][0]}for tag,x,m,z in r.cases()}
    for tag,x in c.t.cases('resident_equal',jobs,render):
        q=x['params'];m=q['missing'];p=q['path']
        assert pilot[q['case']]==set(q['protect'])
        plans=x['parts'][0]['plans']
        dmap=plans[0]['Plan'];masks=plans[1]['Plan']
        for k,mask in masks.items():
            assert len(mask)==len(dmap[p]) and mask.count('0')==m
            assert all(mask[j]=='1'for j in q['protect'])
            assert sum(v=='0'and z=='1'for v,z in zip(mask,dmap[p]))==(m if k=='inside' else 0)
        obs=defaultdict(list);traces={}
        for lab,doc in zip(x['labels'][2:],plans[2:],strict=True):
            state,a,i,j,n=lab[:5]
            chooses=a not in ('native','subset')
            if len(lab)==6:
                info=doc['Plan']
                assert info['mode']==r.MODES[a] and info['transfer']==chooses
                # Modes 11..15 predate the diagnostic fields origin, proposal
                # and reason. Those three static fields retain previous values.
                active={k:info[k]for k in ('mode','transfer','samples')}if a=='gate'else info
                assert active==traces.setdefault(a,active)
                assert sum(map(len,info['samples']))<=16
                assert all(h==1 for arm in info['samples']for pos,h in arm)
                assert all(pos in q['protect']for pos,h in info['samples'][0])
                continue
            u=c.s.measure(doc,'native',n)
            if i<0:continue
            assert u['path']==p if chooses else u['path']in ('ai','ia')
            assert u['reads']==(m if chooses and state=='inside' and not j else 0)
            obs[state,a,j].append(u)
        yield tag,x,obs
def report():
    for tag,x,z in cases():
        print(tag,[(state,[(a,c.pe(z[state,a,0]),c.pe(z[state,a,1]+z[state,a,2]))for a in x['params']['arms']]) for state in ('outside','inside')])
if __name__=='__main__':
    if '--guest'in sys.argv:c.t.guest(jobs,render)
    else:report()
