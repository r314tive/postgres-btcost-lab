"""Static skip-AM price alone, on the upstream executor. ABBA within table,
reversed BAAB across twins. No hidden GUC, MCV slot or index read."""
import inspect,sys,random
from statistics import median
from collections import defaultdict,Counter
if __package__:from . import tid_edge as e,heap_wire as w
else:import tid_edge as e,heap_wire as w
hp=e.hp;t=e.t;u=w.u
NAMES=['base','btedgeonly']
def jobs():
    for tag,q in e.jobs():
        if q['group'] in ('boundary-b8-d1','boundary-b32-d3'):
            vs=NAMES[::(-1 if q['extra'] else 1)]
            yield tag,dict(q,stage='repeat',target_pages=q['leaves']+2,order=vs+vs[::-1],runs=15,reps=3)
    for b,L,S in [(8,261,[97,126,161,134,173]),(32,1051,[24,34,41,29,44])]:
        for j,leaf in enumerate(S):
            N=L*leaf-L//2
            group=f'only-b{b}-d{j}'
            k=leaf+1 if j<3 else leaf//3 if j==3 else leaf*3
            g=N//k
            ranks=[(g-1)*((3*i+2*j)%8)//7 for i in range(8)]
            sizes=[v+j*(3+i)for i,v in enumerate([25,53,114,169,215,296,404,715])]
            order=NAMES.copy();random.Random(group+'static').shuffle(order)
            for extra in ((0,1) if j%2==0 else (1,0)):
                tag=group+'-x'+str(extra)
                q=dict(tag=tag,k=19,initial=76,n=N,width=[171,126,257,153,216][j],block=b,layout='fan',
                       arms=hp.p.p.ARM,sizes=sizes,hook=hp.d.c.LIB,hook_build=hp.d.c.BUILD,
                       L=L,per=g,actual=k+extra,ranks=ranks,offsets=[r*k for r in ranks],
                       panel='above' if extra else 'below',group=group,extra=extra,leaves=k-1,target_pages=leaf+2)
                assert max(i+v for i,v in enumerate(q['offsets'],1))<N
                vs=order[::(-1 if extra else 1)]
                yield tag,dict(hp.p.v.params(q,'edge' if j<3 else 'far'),order=vs+vs[::-1],runs=15,reps=3,client=u.pr.CLIENT[str(b)])
def render(q):
    setup=e.render(q)[0]
    if q['stage']!='repeat':
        assert setup.count('hashint4(i+2701)')==1
        setup=setup.replace('hashint4(i+2701)','hashint4(i+3126)')
    params=dict(q,tag=q['group'])
    _,client,labels=u.pr.render(params)
    probe,lb=hp.d.v.p.batch(params)
    tests,ex=hp.d.v.p.batch(dict(params,arms=['native'],reps=1))
    tests=tests.replace('force_custom_plan','force_generic_plan')
    text=client+'--BOUNDARY--\nSELECT 1 AS complete \\gset\n--FORCED--\n'+probe+tests
    return setup,hp.p.keys(q,text),[['client',*r]for r in labels]+[['forced',*r]for r in lb]+[['generic',*r]for r in ex]
def cases():
    for tag,x in t.cases('tid_only',jobs,render):
        q=x['params'];z=defaultdict(list);f=defaultdict(list);cnt=Counter()
        assert x['aux_query']==e.AUX and x['aux']['actual']==x['aux']['highest']==q['actual']
        assert x['physical'][-1]['relpages']==q['target_pages']
        assert next(r['n_distinct'] for r in x['stats']if r['attname']=='tenant_id')==q['actual']
        assert q['order']==q['order'][::-1] and sorted(q['order'][:2])==NAMES
        assert 'LOAD' not in x['probe'].split('--FORCED--')[0]
        for j,part in enumerate(x['parts']):
            v=part['v']
            for (kind,i,mode,k),doc in zip(x['labels'],part['plans'],strict=True):
                if kind!='client':
                    act,key,rep=i,mode,k
                    a=hp.p.p.s.h.s.measure(doc,act,1)
                    if rep>=0:f[v,'generic'if kind=='generic'else act,key].append(a)
                else:
                    a=doc['Plan']
                    if not k:
                        assert a['C']+a['G']==8 and (a['C']==8 if mode=='force_custom_plan'else a['G']==8 if mode=='force_generic_plan'else a['C']>=5)
                        if i>=0:cnt[v,mode,a['G']]+=1
                    else:
                        assert a['n']==1 and a['ns']>0
                        if i>=0:z[v,mode,int(j>=2),i].append(dict(k=k,pe=a['ns']/1000))
        assert len(z)==2*3*2*q['runs'] and all(len(rr)==8 for rr in z.values())
        assert len(f)==2*9*8
        for (v,act,k),rr in f.items():
            assert len(rr)==(2 if act=='generic'else q['reps']*2)
            assert len({(a['path'],a['cost'],a['n'],a['b'])for a in rr})==1
            a=rr[0]
            assert a['b']==f['base',a['path'],k][0]['b']
            if act in ('generic','a','ba','seq'):
                assert all(a[u]==f['base',act,k][0][u] for u in ('cost','path','b'))
        yield tag,x,z,cnt,f
def table(xs,mode):return u.table([row[:4] for row in xs],mode,names=NAMES)
def report(xs):
    for group in ('repeat','edge','far',8,32,None):
        rr=[r for r in xs if r[1]['params']['stage']==group or (r[1]['params']['stage']!='repeat' and (not group or group==r[1]['params']['block']))]
        if not rr:continue
        for mode in u.MODES:
            data=table(rr,mode)
            print(group,mode,len(rr),u.compare(data,*NAMES)[:5])
        print(group,[(sum(f[v,'native',k][0]['b']for *_,f in rr for k in range(1,9)),
           sum(median(a['us']for a in f['base',f[v,'native',k][0]['path'],k])for *_,f in rr for k in range(1,9)))for v in NAMES])
if __name__=='__main__':
    if '--guest'in sys.argv:
        AUX=e.AUX;exec(inspect.getsource(e.guest),globals());guest()
    else:report(list(cases()))
