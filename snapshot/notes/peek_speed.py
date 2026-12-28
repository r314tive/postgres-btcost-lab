"""Server clock on single messages with 20 EXECUTEs, no per-call EXPLAIN or DEBUG."""
from collections import defaultdict,Counter
from statistics import median
import random,sys
if __package__:
    from . import peek_gate as g
else:
    import peek_gate as g
pt,t=g.pt,g.t
DESIGN=('b8-w320-k1-n18000','b32-w968-k1-n4500','b8-w280-k45-n4500','b8-w1000-k225-n4500',
        'b32-w700-k110-n4000','b8-w280-k45-n4500-avoid','b8-w320-k4-n4500-fresh','b8-w1060-k125-n9200-uniform')
def jobs():
    z=dict(g.jobs())
    for i,tag in enumerate(DESIGN):
        vs=g.NAMES[::1 if i%2 else -1]
        yield tag,dict(z[tag],order=vs+vs[::-1],reps=5)
def seqs(p):
    return dict(pt.streams(p),cold='RA'*10,cross='C'*5+'XYC'*5)
def render(p):
    load=g.render(p)[0]
    keys=pt.keys(p)
    seq=seqs(p)
    lines=['SET client_min_messages=warning;']
    labels=[]
    for i in range(-1,p['reps']):
        pairs=[(m,name)for m in ('auto','force_custom_plan')for name in seq]
        random.Random(p['tag']+'#'+str(i)).shuffle(pairs)
        for m,name in pairs:
            lines+=['SET plan_cache_mode='+m+';','PREPARE probe(text,bigint) AS '+pt.ld.routing.statement('custom')+';']
            # psql \; separates statements within a single simple-query message.
            calls=["SELECT set_config('lab.t0',clock_timestamp()::text,false)"]
            calls+=['EXECUTE probe('+keys[k]+')' for k in seq[name]]
            calls+=["SELECT set_config('lab.us',(round(extract(epoch from (clock_timestamp()-current_setting('lab.t0')::timestamptz))*1000000))::text,false)"]
            lines+=[r' \; '.join(calls)+r' \g /dev/null',
                """SELECT json_build_array(json_build_object('Plan',json_build_object(
                    'us',current_setting('lab.us')::bigint,'n_generic',generic_plans,'n_custom',custom_plans)))
                   FROM pg_prepared_statements WHERE name='probe';""",'DEALLOCATE probe;']
            labels.append([m,name,i])
    return load,'\n'.join(lines)+'\n',labels
def cases():
    before={tag:(x,z)for tag,x,refs,z in g.cases()if tag in DESIGN}
    # Separate rebuilds can differ in VACUUM's visibility map. The two
    # versions in each timing trial must still share the entire fixture.
    def phys(x):return [{k:v for k,v in d.items()if k not in ('relfilenode','relallvisible')}for d in x['physical']]
    for tag,x in t.cases('peek_speed',jobs,render):
        old,z=before[tag]
        assert old['setup']==x['setup'] and old['stats']==x['stats'] and phys(x)==phys(old)
        if [r['relallvisible'] for r in old['physical']]!=[r['relallvisible'] for r in x['physical']]:
            print('visibility map differs across reloads',tag)
        ys=defaultdict(list)
        for part in x['parts']:
            v=part['v']
            for (m,name,i),doc in zip(x['labels'],part['plans']):
                d=doc['Plan']
                n=sum(r['chosen']=='generic'for r in z[v,name])if m=='auto'else 0
                assert (d['n_generic'],d['n_custom'])==(n,20-n),(tag,v,m,name,d,n)
                assert d['us']>0
                if i>=0:ys[v,m,name].append(d['us'])
        assert len(ys)==20 and all(len(r)==10 for r in ys.values())
        yield tag,ys
def audit():
    xs=list(cases())
    for m in ('auto','force_custom_plan'):
        for name in ('duo','tail','prefix','cold','cross','all'):
            pairs=[(tag,u,*[median(y[v,m,u])for v in g.NAMES])for tag,y in xs for u in seqs({}) if name in (u,'all')]
            print(m,name,len(pairs),sum(a for tag,u,a,b in pairs),sum(b for tag,u,a,b in pairs),sum(b<a for tag,u,a,b in pairs),
                  min((b/a,tag,u)for tag,u,a,b in pairs),max((b/a,tag,u)for tag,u,a,b in pairs))
if __name__=='__main__':
    if '--guest' in sys.argv:t.guest(jobs,render)
    else:audit()
