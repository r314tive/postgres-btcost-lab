"""Trace PostgreSQL's actual cached-plan choices and timeline."""
import sys,random,math
from statistics import median
from collections import Counter,defaultdict
if __package__:
    from . import resident_new as n
else:import resident_new as n
r=n.r
c=r.c
s=c.s
t=s.t
PLUGIN={
  "source": "202ec22d397d21e4775f06d3a0ec56b0eade65d87c976f27cec33a45cf753bff",
  "8": "f1f0865625e4cc40c227f1457a05f4cd6643143c5297d6d44bc59703fcf3a65a",
  "32": "f1f0865625e4cc40c227f1457a05f4cd6643143c5297d6d44bc59703fcf3a65a"
}
NAMES=['base']
ARMS=['auto','custom','generic','delay','auto16']
SEQ={'tiny':'LRRLLRRRLLRLRLRL','wide':'BBBBBLLRERLLRRLR','rare':'LLRRLBBBBBERLRLR',
     'flip':'LRLLRERLLRLRBBEB','empty':'EEEEEEREEELBEEER'}
RENAME={'L':'only_a','R':'only_i','E':'empty','B':'bulk'}
def params(q,arms=ARMS,seq=SEQ,reps=5,order=NAMES):
    return dict(q,arms=arms,seq=seq,reps=reps,order=order,probe=PLUGIN[str(q['block'])])
def jobs():
    for tag,q in n.jobs():
        yield tag,params(dict(q,suite='reuse_train'))
def setting(a,j):
    mode={'custom':'force_custom_plan','generic':'force_generic_plan','delay':'force_custom_plan'}.get(a,'auto')
    route=16 if a in ('delay','auto16') and j>0 else 0
    return mode,route
def begin():
    return ["LOAD '$libdir/bt_reuse';","LOAD '$libdir/bt_aware';",*s.begin()[1:3],"SET LOCAL work_mem='16384kB';"]
def init(q,load):
    return c.fixture(q,load).replace('bt_resident','bt_aware')+s.c.load_hook().replace('bt_bitmap','bt_reuse').replace(s.c.LIB,q['probe'])
def reset(cold):
    return rf"""SELECT lab_set_pages('t','{int(not cold)}') AS h, lab_set_pages('t_a','{int(not cold)}') AS a,
       lab_set_pages('t_by_id','{int(not cold)}') AS i \gset"""
def batch(q,load,args,control=setting):
    lines=begin()
    labels=[]
    rng=random.Random(q['tag']+q['suite'])
    for rep in range(q['reps']):
        seq=[(which,a)for which in q['seq']for a in q['arms']]
        rng.shuffle(seq)
        for which,a in seq:
            lines+=[reset(which.startswith('cold')),s.begin()[-1]]
            for j,k in enumerate(q['seq'][which]):
                mode,route=control(a,j)
                cmd,rows=args[k]
                lines+=[f"SET LOCAL plan_cache_mode={mode};",f"SET LOCAL lab.path={route};",
                        s.c.pt.ld.EXPLAIN+'EXECUTE probe('+cmd+');']
                labels.append([which,a,rep,j,k,rows])
            lines+=['SET LOCAL lab.path=0;','DEALLOCATE probe;']
    lines+=['ROLLBACK;']
    return init(q,load),'\n'.join(lines)+'\n',labels
def render(q):
    with n.data():return batch(q,n.d.fixture(q),{k:n.d.keys(q)[v]for k,v in RENAME.items()})
def observe(x,part,control=setting):
    z=defaultdict(list)
    for (name,a,i,j,k,nrows),doc in zip(x['labels'],part['plans'],strict=True):
        u=s.measure(doc,'native',nrows)
        code=doc['Origin']
        row=dict(u,k=k,code=code,pe=round(u['us']+u['prep']),stamp={col:doc[col]for col in
                  ('Built','NC','NG','SumC','PriceG','Price','Surcharge','VersionG')})
        out=z[name,a,i]
        assert len(out)==j
        prev=out[-1]['stamp'] if j else dict(NC=0,NG=0,Built=0,SumC=0,PriceG=-1,VersionG=0)
        cur=row['stamp']
        assert cur['NC']==prev['NC']+(code=='C') and cur['NG']==prev['NG']+(code=='G')
        assert cur['NG']+cur['NC']==j+1
        assert math.isclose(cur['SumC'],prev['SumC']+(cur['Price']+cur['Surcharge']if code=='C'else 0),abs_tol=1e-7)
        if code=='G':assert cur['Price']==cur['PriceG'] and cur['VersionG']>0
        if prev['VersionG']:
            assert cur['VersionG']==prev['VersionG'] and cur['PriceG']==prev['PriceG']
        built=int(not prev['VersionG'] and cur['VersionG']>0)
        assert cur['Built']==prev['Built']+built+(code=='C')
        mode,_=control(a,j)
        if mode=='auto':
            assert built==int(prev['NC']>=5 and not prev['VersionG'])
            expected='G'if prev['NC']>=5 and cur['PriceG']<prev['SumC']/prev['NC']else 'C'
            assert expected==code,(a,j,k,cur,prev,code)
        elif mode=='force_generic_plan':assert code=='G'
        elif mode=='force_custom_plan':assert code=='C'
        row['tried']=built
        out.append(row)
    for (name,a,i),seq in z.items():
        assert ''.join(u['k']for u in seq)==x['params']['seq'][name]
        assert len({u['path'] for u in seq if u['code']=='G'})<=1
    return z
def cases():
    for tag,x in t.cases('reuse_train',jobs,render):
        yield tag,x,observe(x,x['parts'][0])
def episodes(xs):
    for tag,x,z in xs:
        q=x['params']
        for name in q['seq']:
            yield tag,name,{a:[z[name,a,i]for i in range(q['reps'])]for a in q['arms']}
def price(rr):return median(sum(u['pe']for u in run)for run in rr)
def report(xs):
    points=list(episodes(xs))
    for key in list(SEQ)+['all']:
        rows=[(tag,v)for tag,name,v in points if key=='all'or name==key]
        print(key,[(a,sum(price(v[a])for _,v in rows))for a in ARMS])
    for tag,name,v in points:
        if name in ('tiny','wide','rare'):
            print(tag[:3],name,[(a,price(v[a]),''.join(u['code']for u in v[a][0]).count('G'))for a in ARMS],
                  v['generic'][0][0]['path'])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
