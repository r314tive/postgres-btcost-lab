"""Constrained cache sampling and adversarial residency, with matched controls."""
from collections import defaultdict,Counter
from statistics import median
import random,sys
if __package__:
    from . import clock_hold as h
else:import clock_hold as h
s=h.s
t=s.t
PLUGIN={
  "source": "b6f26ff248c1bb699cbecd19f8667a0e9773ccbc066a707a8b9b2b063503d135",
  "8": "c9c83adb05414569a6e5f4892db6c4d2bcde3c7e2c2a1761316b2a63b3599c92",
  "32": "c9c83adb05414569a6e5f4892db6c4d2bcde3c7e2c2a1761316b2a63b3599c92"
}
NAMES=['base']
MODES={**{a:h.ARMS.index(a)for a in h.ARMS},'gate':11,'sham':12,'split':13,'soft':14,'four':15}
CONFIG={'cold':('zero','0','0'),'hot':('one','1','1'),'index':('zero','1','1'),'heap':('one','0','0'),
        'only_a':('one','1','0'),'only_i':('one','0','1'),'fixed':('fixed','1','1'),
        'except':('except','1','1'),'scattered':('scattered','1','1'),'half':('half','1','1'),
        'a':('a','1','1'),'i':('i','1','1'),'anti_a':('anti_a','1','1'),'anti_i':('anti_i','1','1'),
        'same_a':('same_a','1','1'),'same_i':('same_i','1','1')}
ARMS=['native','transfer','gate','sham','split','soft','four']
STATES=['cold','hot','index','heap','fixed','except','half','scattered']
def params(p):
    return dict(p,order=NAMES,hook=PLUGIN[str(p['block'])])
def jobs():
    for tag,q in h.d.jobs():
        if q['case'] in (8,3,1,10):
            yield tag,params(dict(q,suite='resident',reps=7,keys=['empty'],states=STATES,arms=ARMS))
def fixture(q,load):
    return load+s.c.load_hook().replace('bt_bitmap','bt_resident').replace(s.c.LIB,q['hook'])+"""
CREATE FUNCTION lab_sample() RETURNS text AS '$libdir/bt_resident','lab_sample'
   LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
CREATE FUNCTION lab_mask(int,int) RETURNS text AS '$libdir/bt_resident','lab_mask'
   LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
CREATE FUNCTION lab_set_pages(regclass,text) RETURNS int AS '$libdir/bt_resident','lab_set_pages'
   LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
REVOKE ALL ON FUNCTION lab_sample(), lab_mask(int,int), lab_set_pages(regclass,text) FROM PUBLIC;
"""
def preface(q):
    lines=s.begin()
    lines[0]=lines[0].replace('bt_bitmap','bt_resident')
    lines+=["SET LOCAL work_mem='16384kB';",r"""SELECT pg_relation_size('t')/current_setting('block_size')::int AS nt \gset
SELECT repeat('1',:nt) AS one, repeat('0',:nt) AS zero, lab_mask(:nt,17) AS fixed,
       translate(lab_mask(:nt,17),'10','01') AS "except",
       string_agg(((hashint4(j)&3)<>0)::int::text,'' ORDER BY j) AS scattered,
       string_agg(((hashint4(j)&1)<>0)::int::text,'' ORDER BY j) AS half
FROM generate_series(0,:nt-1)j \gset"""]
    return lines
def key_masks(cmd):
    a,i=cmd.rsplit(',',1)
    return rf"""
WITH pages AS (
    SELECT (ctid::text::point)[0]::int AS b,
           bool_or(a=({a}))::int AS has_a, bool_or(id=({i}))::int AS has_i,
           bool_or(a=({a}) AND id=({i}))::int AS joint,count(*) AS live
    FROM t GROUP BY 1
), ranked AS (
    SELECT *,row_number() OVER (ORDER BY has_a,b) AS ra,
             row_number() OVER (ORDER BY has_i,b) AS ri FROM pages)
SELECT string_agg(has_a::text,'' ORDER BY b) AS a, string_agg(has_i::text,'' ORDER BY b) AS i,
       string_agg(joint::text,'' ORDER BY b) AS joint,
       string_agg(live::text,',' ORDER BY b) AS occupancy,
       string_agg((1-has_a)::text,'' ORDER BY b) AS anti_a,
       string_agg((1-has_i)::text,'' ORDER BY b) AS anti_i,
       string_agg((ra<=(SELECT sum(has_a)FROM pages))::int::text,'' ORDER BY b) AS same_a,
       string_agg((ri<=(SELECT sum(has_i)FROM pages))::int::text,'' ORDER BY b) AS same_i
FROM ranked \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
 'a',:'a','i',:'i','same_a',:'same_a','same_i',:'same_i','joint',:'joint','occupancy',:'occupancy',
 'fixed',:'fixed','half',:'half','scattered',:'scattered')));
"""
def reset(state):
    heap,xa,xi=CONFIG[state]
    return rf"""SELECT lab_set_pages('t',:'{heap}') AS done_t,
       lab_set_pages('t_a','{xa}') AS done_a,
       lab_set_pages('t_by_id','{xi}') AS done_i \gset"""
def batch(q,load,args):
    rng=random.Random(q['tag']+q['suite'])
    lines=preface(q);labels=[]
    for k in q['keys']:
        cmd,n=args[k]
        lines+=[key_masks(cmd)]
        labels.append([k,'map'])
        lines+=[s.c.pt.ld.EXPLAIN+'EXECUTE probe('+cmd+');']
        labels.append([k,'warmup'])
        for i in range(q['reps']):
            pairs=[(state,a)for state in q['states']for a in q['arms']]
            rng.shuffle(pairs)
            for state,a in pairs:
                seed=17 if state in ('fixed','except') else 1009*(i+1)+17
                lines+=[reset(state),f'SET LOCAL lab.seed={seed};',f"SET LOCAL lab.path={MODES[a]};",
                        s.c.pt.ld.EXPLAIN+'EXECUTE probe('+cmd+');',"SET LOCAL lab.path=0;"]
                lab=[k,state,a,i,seed,n]
                labels.append(lab)
                if MODES[a]>=11:
                    lines+=["SELECT json_build_array(json_build_object('Plan',lab_sample()::json));"]
                    labels.append(lab+['sample'])
    lines+=['DEALLOCATE probe;','ROLLBACK;']
    return fixture(q,load),'\n'.join(lines)+'\n',labels
def render(q):
    return batch(q,h.d.fixture(q),h.d.keys(q))
def inverse(mask):
    return mask.translate(str.maketrans('01','10'))
def observed(x):
    obs=defaultdict(list);masks={}
    for lab,doc in zip(x['labels'],x['parts'][0]['plans'],strict=True):
        if len(lab)==2:
            k,what=lab
            if what=='map':
                d=dict(doc['Plan'])
                n=len(d['a'])
                assert n==next(c['relpages']for c in x['physical'] if c['relname']=='t')
                d.update(anti_a=inverse(d['a']),anti_i=inverse(d['i']),zero='0'*n,one='1'*n)
                d['except']=inverse(d['fixed'])
                assert d['fixed'].count('1')==min(16,n)
                masks[k]=d
            continue
        k,state,a,i,seed,n=lab[:6]
        key=k,state,a
        if len(lab)==6:
            u=s.measure(doc,a if a in s.c.CTRL else 'native',n)
            u.update(seed=seed,rep=i,pr=doc['Planning']['Shared Read Blocks'])
            obs[key].append(u)
        else:
            u=obs[key][-1];assert u['rep']==i
            trace=doc['Plan'];arms=trace['samples']
            assert trace['mode']==MODES[a] and sum(map(len,arms))<=16
            assert len(arms[0])==min(len(masks[k]['a']),{'split':12,'four':4}.get(a,16))
            assert all(len(set(j for j,r in arm))==len(arm)for arm in arms)
            flag=CONFIG[state][0]
            assert all(r==int(masks[k][flag][j])for j,r in arms[0])
            assert all(r in (-1,0,1) for arm in arms for j,r in arm)
            ok=all(r==1 for arm in arms for j,r in arm) and a!='sham'
            if a=='soft':ok=sum(r for j,r in arms[0])*4>=3*len(arms[0])
            assert ok==trace['transfer']
            u.update(new=ok,trace=trace)
    for (k,state,a),rr in obs.items():
        assert len(rr)==x['params']['reps']
        for u in rr:
            if 'new' in u:
                ref='transfer'if u['new']else 'native'
                v=obs[k,state,ref][u['rep']]
                assert u['path']==v['path'] and u['n']==v['n']
    return masks,obs
def cases():
    for tag,x in t.cases('cache_core',jobs,render):
        yield tag,x,*observed(x)
def pe(rs):return median(round(u['prep']+u['us'])for u in rs)
def report():
    for tag,x,m,z in cases():
        print(tag)
        for state in x['params']['states']:
            print(state,*[(a,pe(z['empty',state,a]),sum(u.get('new',0)for u in z['empty',state,a]))for a in ARMS])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report()
