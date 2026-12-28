"""Per-visit traces for the skip-scan phase problem. Only the server
with the trace patch returns per-page records. Compare it to stock first.
"""
import random,re,sys
if __package__:from . import jointleaf_period as j
else:import jointleaf_period as j
d=j.d
t=j.t
r=j.a.r
NAMES=['base','btphases']
PLUGIN={'source':'92f38ca5ef2a27c8ee5595b0fdd2f32f1e591295a28dbe64b4e8d2362a1f5bc1',
        '8':'5d4ee612463cf178efe3992621c08783960c3020f3f74445e7adaa73f11fe876',
        '32':'ab2f4d57cc836f878f5e178501d24f66b650092bf6de9e49ba4fa496f58dab39'}
ID=r.p.ID
def jobs():
    for b,L,k,g in [(8,261,40,270),(8,261,30,270),(8,261,10,290),(8,261,88,264),
                    (8,261,3,348),(8,261,4,348),(8,261,5,348),(8,261,17,348),
                    (8,261,12,261),(8,261,18,262),(8,261,25,258),(8,261,35,111),
                    (8,261,53,49),(8,261,64,208),(8,261,10,630),
                    (32,1051,42,1052),(32,1051,13,2125),(32,1051,18,614)]:
        ranks=[0,1,L//4,L//2,L-2,L-1,L,L+1] if g>L+1 else [0,1,g//8,g//4,g//2,g-3,g-2,g-1]
        tag=f'path-b{b}-k{k}-g{g}'
        order=NAMES.copy();random.Random(tag).shuffle(order)
        q=dict(tag=tag,k=k,initial=4*k,n=g*k,width=140,block=b,layout='fan',
               arms=['i'],sizes=[310]*8,hook=d.c.LIB,hook_build=d.c.BUILD,L=L,per=g,ranks=ranks,
               offsets=[i*k-j for j,i in enumerate(ranks)])
        yield tag,dict(r.p.v.params(q,'path'),order=order,reps=2,meter=PLUGIN[str(b)])
def render(q):
    load,probe,labels=d.render1(q,r.fixture(q))
    swap={str(ID+43*j):str(ID+43*(1+rk*q['k']))for j,rk in enumerate(q['ranks'],1)}
    probe=re.sub(r'\b[0-9]{10}\b',lambda m:swap[m[0]],probe)
    return load.replace('bt_tail_dm','bt_tail_pht'),re.sub('s000000[1-8]','s0000001',probe),labels
def rank(q,root):
    cond=root['Index Cond']
    a=re.fullmatch(r"\(id = '(\d+)'::bigint\)",cond)
    assert a and root['Index Name']=='t_by_id' and root['Scan Direction']=='Forward'
    v,off=divmod(int(a[1])-ID-43,43*q['k'])
    assert off==0 and 0<=v<q['per']
    return v
def observe(x):
    logs={}
    parts=[]
    q=x['params']
    for part in x['parts']:
        plans=[]
        for (arm,k,i,m),doc in zip(x['labels'],part['plans'],strict=True):
            if not m:
                assert rank(q,doc['Plan'])==q['ranks'][k-1]
            elif part['v']=='btphases':
                meter,pages=doc['Plan']
                assert len(pages)==meter[5] and sum(v[19] for v in pages)==meter[17]
                if i>=0:
                    assert len(pages)>0 and sum(v[18] for v in pages)==1
                    assert logs.setdefault(k,pages)==pages
                doc={'Plan':meter}
            plans.append(doc)
        parts.append(dict(v='btmeter' if part['v']=='btphases' else 'base',plans=plans))
    z=d.observe(dict(x,parts=parts))
    return z,logs
def cases():
    for tag,x in t.cases('phase_path',jobs,render):
        assert x['aux']['actual']==x['params']['k']
        assert all(row[4]==x['params']['L']for row in x['aux']['leaves'][:-1])
        yield tag,x,*observe(x)
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render,d.AUX)
    else:
        for tag,x,z,logs in cases():
            print(tag,[(rk,len(logs[k]),sum(r[1] for r in logs[k]),sum(r[-1]>0 for r in logs[k]))for k,rk in enumerate(x['params']['ranks'],1)])
