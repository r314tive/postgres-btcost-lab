"""Generic dispatch pilot. Input MCVs are estimated once; no actual row counts enter the router."""
import sys,math
from collections import Counter,defaultdict
from statistics import median
if __package__:
    from . import reuse_train as h
else:import reuse_train as h
t=h.t
s=h.s
NAMES=['base']
PLUGIN={
  "source": "bf639d8ee7343e5153345dcc5996d0ad589988a9d15b499249da8c1dea7d4a0e",
  "8": "5ac933f5aec676ed78d293ea56f00e76d92e8be1293b43d82668826ef680556b",
  "32": "4a5dcdce5836685c549ff6ff5a9859d71d7ce7b9f50db12bb12b6a59372c3efb"
}
ARMS=['auto','custom','generic','delay','mux2','mux7','auto7']
def params(q,seq=h.SEQ,reps=3,arms=ARMS):
    return h.params(dict(q,hook=PLUGIN[str(q['block'])]),arms,seq,reps)
def jobs():
    for tag,q in h.jobs():
        if q['case'] in (1,4,8):
            yield tag,params(dict(q,suite='mux'))
def setting(a,j):
    if a.startswith('mux'):return 'force_generic_plan',20 if a=='mux2' else 21
    if a=='auto7':return 'auto',21
    return h.setting(a,j)
def batch(q,load,args):
    sql,probe,labels=h.batch(q,load,args,setting)
    return sql.replace('bt_aware','bt_mux'),probe.replace('bt_aware','bt_mux'),labels
def render(q):
    with h.n.data():return batch(q,h.n.d.fixture(q),{k:h.n.d.keys(q)[v]for k,v in h.RENAME.items()})
def observe(x):
    z=defaultdict(list)
    for (name,a,i,j,k,nrows),doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
        plan=doc['Plan'];code=doc['Origin'];mux=plan['Node Type']=='Custom Scan'
        mode,route=setting(a,j)
        assert mux==(route>=20 and code=='G')
        if mux:
            [child]=plan['Plans']
            assert plan['Actual Rows']==child['Actual Rows']==nrows
            assert plan['Actual Loops']==child['Actual Loops']==1
            u=s.measure(dict(doc,Plan=child),'native',nrows)
            assert h.c.s.c.ACT[plan['Selected']]==u['path']
            assert plan['Menu']==(2 if route==20 else 7)
            u.update(inputs=(plan['A estimate'],plan['I estimate'],plan['Groups']),chosen=plan['Selected'],
                     root_b=s.c.B(plan),root_reads=plan['Shared Read Blocks'])
        else:u=s.measure(doc,'native',nrows)
        stamp=tuple(doc[c]for c in ('Built','NC','NG','SumC','PriceG','VersionG'))
        out=z[name,a,i]
        assert len(out)==j
        prev=out[-1]['stamp'] if j else (0,0,0,0,-1,0)
        built,nc,ng,cost,generic,version=stamp
        assert nc==prev[1]+(code=='C') and ng==prev[2]+(code=='G')
        assert nc+ng==j+1
        assert math.isclose(cost,prev[3]+(doc['Price']+doc['Surcharge']if code=='C'else 0),abs_tol=1e-7)
        if code=='G':assert doc['Price']==generic and version>0
        if prev[5]:assert version==prev[5] and generic==prev[4]
        trial=int(not prev[5] and version>0)
        assert built==prev[0]+trial+(code=='C')
        if mode=='auto':
            assert trial==int(prev[1]>=5 and not prev[5])
            expected='G'if prev[1]>=5 and generic<prev[3]/prev[1]else 'C'
            assert expected==code
        elif mode=='force_generic_plan':assert code=='G'
        else:assert code=='C'
        out.append(dict(u,k=k,code=code,pe=round(u['us']+u['prep']),stamp=stamp,mux=mux))
    for (name,a,i),seq in z.items():
        assert ''.join(u['k']for u in seq)==x['params']['seq'][name]
        assert len({u['path']for u in seq if u['code']=='G'and not u['mux']})<=1
    return z
def cases():
    for tag,x in t.cases('reuse_mux',jobs,render):
        yield tag,x,observe(x)
def report(xs,arms=ARMS):
    points=list(h.episodes(xs))
    for key in list(dict.fromkeys(k for _,k,_ in points))+['all']:
        rows=[(tag,v)for tag,name,v in points if key=='all'or name==key]
        print(key,[(a,sum(h.price(v[a])for _,v in rows))for a in arms])
    for tag,x,z in xs:
        print(tag,{a:{u['k']:(u.get('inputs'),u['path'])for (_,b,i),seq in z.items() if b==a and not i for u in seq}for a in ('mux2','mux7')if a in arms})
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
