"""Exercise real tbm_add_tuples on collision-free inputs, no heap fetches."""
from statistics import median
from collections import defaultdict
import sys
if __package__:
    from . import tbm_policy as p, tbm_adversary as adv, bitmap_model as sim
else:
    import tbm_policy as p,tbm_adversary as adv,bitmap_model as sim
t=p.t
def jobs():
    for m in (1024,2048,4096):
        tag='b8-m'+str(m)
        vs=p.NAMES[::1 if m==1024 else -1]
        yield tag,dict(tag=tag,block=8,cap=m,order=vs+vs[::-1],hook=p.loss.LIB[8],build=p.loss.BUILD)
def render(q):
    cap=q['cap'];mem=cap//16
    seq=adv.pages(cap)
    assert len(seq)==2*cap and len(set(seq))==len(seq)
    setup=rf"""SELECT 1 / ((encode(sha256(pg_read_binary_file(setting || '/bt_repack.so')),'hex')='{q['hook']}')::int) AS verified FROM pg_config WHERE name='PKGLIBDIR' \gset
CREATE FUNCTION bt_repack(tid[],int) RETURNS text AS '$libdir/bt_repack','bt_repack' LANGUAGE C STRICT VOLATILE PARALLEL UNSAFE;
REVOKE ALL ON FUNCTION bt_repack(tid[],int) FROM PUBLIC;
CREATE TABLE t (id int,tids tid[]) WITH (autovacuum_enabled=false);
"""
    for k,data in enumerate((seq,seq[:cap]+seq[cap:][::-1])):
        setup+=f"INSERT INTO t VALUES({k},ARRAY[" + ','.join(f"'({b},1)'::tid"for b in data)+"]);\n"
    setup+='VACUUM (ANALYZE) t;\n'
    lines=[];labels=[]
    for i in range(-1,5):
        for k in (0,1)[::1 if i%2 else -1]:
            if i<0:
                lines.append(f"SELECT json_build_array(json_build_object('Plan',bt_repack(tids,{mem})::json)) FROM t WHERE id={k};")
            else:
                calls=["SELECT set_config('lab.t0',clock_timestamp()::text,false)"]
                calls+=[f"SELECT length(bt_repack(tids,{mem})) FROM t WHERE id={k}"]*3
                calls+=["SELECT set_config('lab.us',(round(extract(epoch from (clock_timestamp()-current_setting('lab.t0')::timestamptz))*1000000))::text,false)"]
                lines+=[r' \; '.join(calls)+r' \g /dev/null',
                        "SELECT json_build_array(json_build_object('Plan',current_setting('lab.us')::bigint));"]
            labels.append([k,i])
    return setup,'\n'.join(lines)+'\n',labels
def audit():
    for tag,x in t.cases('tbm_sparse',jobs,render):
        ys=defaultdict(list);counts={}
        cap=x['params']['cap'];seq=adv.pages(cap)
        for part in x['parts']:
            v=part['v']
            for (k,i),doc in zip(x['labels'],part['plans'],strict=True):
                z=doc['Plan']
                if i==-1:
                    if (k,v) not in counts:
                        data=seq if not k else seq[:cap]+seq[cap:][::-1]
                        counts[k,v]=sorted(sim.loss(data,8,cap//16,v))
                    assert z['capacity']==cap and z['pages']==counts[k,v] and z['exact']+len(z['pages'])==2*cap
                else:
                    assert z>0
                    ys[k,v].append(z/3)
        for v in p.NAMES:
            assert len(ys[0,v])==len(ys[1,v])==10
            a,b=[median(ys[k,v])for k in (0,1)]
            print(tag,v,len(counts[0,v]),len(counts[1,v]),round(a,2),round(b,2),round(a/b,2))
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:audit()
