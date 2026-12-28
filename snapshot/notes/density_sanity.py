"""Differential checks of both leaf patches against forced sequential scans.
Compare the complete sorted list of row identifiers, including duplicates of id.
"""
import sys,random
if __package__:from . import density_amrun as m
else:import density_amrun as m
t=m.t
d=m.d
c=d.c
NAMES=m.NAMES
N=35473
VALUES=[-9223372036854775808,-33,-7,0,1,7,17,99,777,9223372036854775807]
def jobs():
    for b in (8,32):
        for style in ('cluster','spray','desc','heads'):
            tag=f'verify-b{b}-{style}'
            order=NAMES.copy();random.Random(tag).shuffle(order)
            yield tag,dict(tag=tag,block=b,n=N,style=style,order=order,hook=c.LIB,hook_build=c.BUILD)
def render(q):
    style=q['style']
    tenant={'cluster':'(i-1)/121','spray':'(i*3791)%15169','desc':'(i*41)%3097','heads':'CASE WHEN i%10<7 THEN 1 ELSE 1+i%2881 END'}[style]
    idx='tenant_id DESC NULLS LAST,id DESC NULLS FIRST' if style=='desc'else 'tenant_id,id'
    load=f"""SET max_parallel_workers_per_gather=0;
CREATE TABLE t(id bigint,tenant_id int,a text,stamp int NOT NULL,pad text)
WITH(autovacuum_enabled=false,parallel_workers=0,fillfactor=75);
INSERT INTO t SELECT
   CASE WHEN i%79=0 THEN NULL WHEN i%127=0 THEN '-9223372036854775808'::bigint
        WHEN i%139=0 THEN '9223372036854775807'::bigint
        WHEN i%43=0 THEN -7 WHEN i%41=0 THEN 7 WHEN i%13=0 THEN 0
        ELSE 3000000000::bigint+i END,
   CASE WHEN i%47=0 THEN NULL ELSE {tenant} END,
   (CASE WHEN i%11=0 THEN 'b' ELSE 'a' END)||cohort,i,repeat('v',50)
   FROM generate_series(1,{N}) i CROSS JOIN generate_series(0,2) cohort ORDER BY hashint4(i*7),i;
CREATE INDEX t_a ON t(a);
CREATE INDEX t_by_id ON t({idx});
VACUUM (ANALYZE,PARALLEL 0) t;
UPDATE t SET pad='m' WHERE right(a,1) IN ('1','2') AND stamp%5=0;
DELETE FROM t WHERE right(a,1) IN ('1','2') AND stamp%31=0;
UPDATE t SET id=17 WHERE right(a,1)='2' AND stamp%101=0;
UPDATE t SET a='b2' WHERE right(a,1)='2' AND stamp%19=0;
"""+c.load_hook()
    labels=[];lines=["LOAD '$libdir/bt_bitmap';","SET max_parallel_workers_per_gather=0;","BEGIN ISOLATION LEVEL REPEATABLE READ;"]
    for phase in range(3):
        for k in VALUES:
            for a in ('a','b'):
                for path in ('seq','i','bi'):
                    lines.append('SET LOCAL lab.path='+str(c.ACT.index(path))+';')
                    cond=f" FROM t WHERE a='{a}{phase}' AND id='{k}'::bigint"
                    lines.append(c.pt.ld.EXPLAIN+'SELECT stamp'+cond+';')
                    lines.append("SELECT json_build_array(json_build_object('Plan',array_agg(stamp ORDER BY stamp)))"+cond+';')
                    labels.extend([[phase,k,a,path,0],[phase,k,a,path,1]])
    return load,'\n'.join(lines+['ROLLBACK;'])+'\n',labels
def expected():
    from collections import defaultdict
    ans=defaultdict(list)
    for i in range(1,N+1):
        a='b' if i%11==0 else 'a'
        k=None if i%79==0 else VALUES[0] if i%127==0 else VALUES[-1] if i%139==0 else -7 if i%43==0 else 7 if i%41==0 else 0 if i%13==0 else i+3000000000
        for phase in range(3):
            if phase and i%31==0:break
            if phase==2:
                if i%101==0:k=17
                if i%19==0:a='b'
            if k in VALUES:ans[phase,k,a].append(i)
    return ans
def cases():
    answers=expected()
    for tag,x in t.cases('density_sanity',jobs,render):
        calls=rows=0
        for part in x['parts']:
            for (p,k,a,path,test),doc in zip(x['labels'],part['plans'],strict=True):
                if test:
                    assert (doc['Plan'] or [])==answers[p,k,a]
                    rows+=len(answers[p,k,a]);calls+=1
                else:
                    u=c.read(doc)
                    assert u['path']==path and u['n']==len(answers[p,k,a]),(tag,p,k,a,path,u)
        yield tag,calls,rows
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        xs=list(cases())
        print('loads',len(xs),'full answers',sum(a for _,a,b in xs),'rows',sum(b for _,a,b in xs))
