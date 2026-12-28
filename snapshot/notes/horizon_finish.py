"""Relation-level deltas for EXPLAIN of already cached generic plans."""
from pathlib import Path
import sys
if __package__:
    from . import cold_demo as d,horizon_live as h
else:import cold_demo as d,horizon_live as h
t=d.t
NAMES=d.NAMES
def jobs():
    key='t002654-base-1'
    for pin in (0,1):
        tag='end'+str(pin)
        yield tag,dict(dict(d.c.jobs())[key],tag=tag,pin=pin,order=NAMES.copy())
ST=d.COUNTS.replace("'dead',", """'i',(SELECT idx_blks_read+idx_blks_hit FROM pg_statio_all_indexes WHERE indexrelid='acct_u'::regclass),
   'h',(SELECT heap_blks_read+heap_blks_hit FROM pg_statio_all_tables WHERE relid='acct'::regclass),'dead',""")
def render(q):
    setup=d.c.render(q)[0].replace("'bt_hold'",":'lab'")
    lines=[d.HEADER,setup,'SET random_page_cost=1.1;','SET plan_cache_mode=force_generic_plan;',
           'SET enable_seqscan=off;','SET enable_indexonlyscan=off;']
    labels=[]
    _,key,ver=d.s.arms(dict(q,flip=0))[0]
    for k in ('m','i'):
        lines+=['SET enable_indexscan='+('off'if k=='m'else'on')+';',
                'SET enable_bitmapscan='+('on'if k=='m'else'off')+';',
                f'PREPARE {k}(text,int) AS {h.WSQL};',
                f"EXPLAIN (FORMAT JSON) EXECUTE {k}('{key}',{ver});"]
        labels.append(['prepare',k])
    lines+=['RESET enable_indexscan; RESET enable_indexonlyscan; RESET enable_bitmapscan; RESET enable_seqscan;',ST]
    labels.append(['clock',''])
    for j,k in enumerate('mmmmmimim'):
        if j==2 and not q['pin']:lines.append("ROLLBACK PREPARED :'lab';")
        lines+=[f"{d.s.vs._EXPLAIN} EXECUTE {k}('{key}',{ver});",ST]
        labels+=[['plan',k],['clock',k]]
    if q['pin']:lines.append("ROLLBACK PREPARED :'lab';")
    lines+=['DEALLOCATE i; DEALLOCATE m;','DROP TABLE :"lab".acct;','RESET search_path;','DROP SCHEMA :"lab";']
    return d.render(q)[0],'\n'.join(lines)+'\n',labels
def cases():
    for tag,x in t.cases('horizon_finish',jobs,render):
        for part in x['parts']:
            v=part['v'];rr=[];prev=None
            for (typ,k),doc in zip(x['labels'],part['plans'],strict=True):
                z=doc['Plan']
                if typ=='clock':
                    if prev is not None:
                        di,dh,dt,du=[z[a]-prev[a] for a in ('i','h','read','scans')]
                        assert du==1
                        rr.append((k,z['gid'],b,di,dh,di+dh-b,dt))
                    prev=z
                else:
                    idx=[x for x in t.nodes(z)if 'Index Name'in x]
                    assert len(idx)==1 and idx[0]['Index Name']=='acct_u'
                    assert idx[0]['Node Type']==('Index Scan'if k=='i'else'Bitmap Index Scan')
                    if typ=='plan':
                        name,b,n=t.metric(doc)
                        assert n==1 and b>0
            yield tag,v,rr
def script():return render(next(jobs())[1])[1]
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        for tag,v,r in cases():print(tag,v,r)
