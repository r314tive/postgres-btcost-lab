"""Conditional fallback according to native/proposed paths and targeted cache probes."""
import sys
from collections import Counter,defaultdict
if __package__:
    from . import cache_hold as h
else:import cache_hold as h
c=h.c
s=c.s
t=c.t
PLUGIN={
  "source": "12ae22f8117b46c4a62f09bf0f48ce78ea75b3b8c868b43b2d9aa0d80c5f3345",
  "8": "4653a60b28e8659fb86369c7d3a36cb18a1f5096e2c11b74596ff22f9f9850b4",
  "32": "2c7f53b5a849a42c4c003efdbf82cab9b98d4e0a21c2841d130d74e453c32052"
}
MODES=dict(c.MODES,subset=16,guard=17,edges=18,both=19)
ARMS=['native','transfer','gate','subset','guard','edges','both']
NAMES=['base']
def params(q):return dict(q,hook=PLUGIN[str(q['block'])],arms=ARMS)
def jobs():
    for tag,q in c.jobs():
        yield tag,params(dict(q,suite='resident_replay',reps=5))
def batch(q,load,args):
    before=c.MODES
    try:
        c.MODES=MODES
        sql,probe,labels=c.batch(q,load,args)
    finally:c.MODES=before
    return sql.replace('bt_resident','bt_aware'),probe.replace('bt_resident','bt_aware'),labels
def render(q):
    return batch(q,c.h.d.fixture(q),c.h.d.keys(q))
def observed(x):
    obs=defaultdict(list);masks={}
    for lab,doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
        if len(lab)==2:
            k,what=lab
            if what=='map':
                d=dict(doc['Plan'])
                n=len(d['a'])
                d.update(anti_a=c.inverse(d['a']),anti_i=c.inverse(d['i']),zero='0'*n,one='1'*n)
                d['except']=c.inverse(d['fixed'])
                masks[k]=d
            continue
        k,state,a,i,seed,n=lab[:6]
        key=k,state,a
        if len(lab)==6:
            u=s.measure(doc,'native',n)
            u.update(seed=seed,rep=i,pr=doc['Planning']['Shared Read Blocks'])
            obs[key].append(u)
        else:
            u=obs[key][-1];assert u['rep']==i
            trace=doc['Plan'];arms=trace['samples']
            assert trace['mode']==MODES[a] and sum(map(len,arms))<=16
            mask=masks[k][c.CONFIG[state][0]]
            assert all(r==int(mask[j]) for j,r in arms[0])
            assert all(r in (-1,0,1) for arm in arms for j,r in arm)
            u.update(new=trace['transfer'],trace=trace)
    for (k,state,a),rr in obs.items():
        assert len(rr)==x['params']['reps']
        for u in rr:
            if 'new'not in u:continue
            ref='transfer'if u['new']else 'native'
            v=obs[k,state,ref][u['rep']]
            assert u['path']==v['path'] and u['n']==v['n']
            tr=u['trace']
            if a=='gate':continue
            for key,field in [('native','origin'),('transfer','proposal')]:
                expected=obs[k,state,key][u['rep']]['path']
                assert MODES[expected]==tr[field],(a,k,state,tr,expected)
            if tr['reason']==3:
                assert a in ('edges','both')
                seq=tr['samples']
                col='a'if tr['proposal'] in (1,3)else 'i'
                assert len(seq[1])+len(seq[2])<=8
                if a=='edges':
                    assert all(masks[k][col][j]=='1'for j,h in seq[0])
                if u['new']:
                    assert seq[0] and all(h==1 for arm in seq for j,h in arm)
    return masks,obs
def cases():
    for tag,x in t.cases('resident_core',jobs,render):
        yield tag,x,*observed(x)
def report():
    for tag,x,m,z in cases():
        print(tag)
        for state in x['params']['states']:
            def stats(a):
                seq=z['empty',state,a]
                return c.pe(seq),sum(u.get('new',0)for u in seq)
            print(state,*[stats(a)for a in ARMS],z['empty',state,'edges'][0]['trace']['samples'] if state=='hot' else '')
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report()
