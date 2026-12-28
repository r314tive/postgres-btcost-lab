"""Same table and index, same version counts, two opposite layouts after a partial release."""
import sys
from pathlib import Path
if __package__:
    from . import cold_leaf as leaf,horizon_live as h
else:import cold_leaf as leaf,horizon_live as h
d=leaf.d
t=d.t
NAMES=['base','project','btmiss']
def jobs():
    for flip in range(2):
        tag='pair'+str(flip)
        yield tag,dict(tag=tag,block=8,flip=flip,order=NAMES if not flip else NAMES[::-1])
HEADER=d.HEADER.replace('>= 1','>= 2').replace('a unique prepared transaction','two unique prepared transactions').replace('use the GID printed below to roll back that fixture','check both fixture GIDs below and roll back outstanding ones').replace('cost_sw_','cost_xy_')+r"""SELECT :'lab'||'_later' AS later \gset
\warn Second private prepared transaction :later
CREATE EXTENSION pageinspect WITH SCHEMA :"lab";
CREATE TABLE acct(tenant int, ver int, code text, pad text) WITH (autovacuum_enabled=false);
INSERT INTO acct VALUES (1,-200,'alpha',repeat('x',26)),(1,-200,'bravo',repeat('x',26));
CREATE UNIQUE INDEX acct_u ON acct(code) INCLUDE (tenant) WHERE code IS NOT NULL;
CREATE INDEX acct_ver ON acct(tenant,ver);
BEGIN;
SELECT pg_current_xact_id() AS xid1 \gset
PREPARE TRANSACTION :'lab';
"""
LATER=r"""BEGIN;
SELECT pg_current_xact_id() AS xid2 \gset
PREPARE TRANSACTION :'later';
"""
def update(key,dense,second):
    filler=''if dense else f"""
        INSERT INTO acct(tenant,ver,code,pad)
        SELECT 1,CASE WHEN i % 8 = 0 AND g=1 THEN 1 ELSE {100000 if second else 1000}+i*150+g END,
               NULL,repeat('x',32) FROM generate_series(1,106) g;"""
    expr='CASE WHEN i=64 THEN 1 ELSE -64-i END'if second else'-i'
    return f"""DO $$
BEGIN
    FOR i IN 1..64 LOOP
        UPDATE acct SET ver={expr} WHERE code='{key}';
        IF NOT FOUND THEN RAISE EXCEPTION 'missing row'; END IF;{filler}
        COMMIT;
    END LOOP;
END
$$;"""
PAGES=r"""WITH items AS MATERIALIZED (
 SELECT s.blkno AS leaf, i.itemoffset AS pos, i.dead,
        CASE WHEN strpos(replace(i.data,' ',''),'616c706861')>0 THEN 'alpha'
             WHEN strpos(replace(i.data,' ',''),'627261766f')>0 THEN 'bravo' END AS key,
        split_part(ltrim(i.htid::text,'('),',',1)::int AS heapblk,
        i.htid AS tid
 FROM bt_multi_page_stats('acct_u',1,-1) s
 CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE s.type='l' AND i.htid IS NOT NULL AND i.dead IS NOT NULL
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pins',(SELECT count(*) FROM pg_prepared_xacts WHERE gid IN (:'lab',:'later')),
   'items',json_agg(row_to_json(items) ORDER BY leaf,pos)))) FROM items;
"""
def render(p):
    u,v=('bravo','alpha')if p['flip']else('alpha','bravo')
    out=[HEADER,update(u,False,False),update(v,True,False),LATER,update(u,True,True),update(v,False,True),
         'VACUUM (INDEX_CLEANUP ON, ANALYZE) acct;','SET random_page_cost=1.1;',
         'SET plan_cache_mode=force_generic_plan;']
    labels=[]
    def snapshot(k):
        out.extend([d.c.CAT.replace("'public'","current_schema()"),PAGES])
        labels.extend([['catalog',k,'',0],['pages',k,'',0]])
    def probe(k,arm,n):
        out.append('BEGIN;')
        if arm!='A':
            out.extend(['SET LOCAL enable_seqscan=off;','SET LOCAL enable_indexonlyscan=off;',
                   'SET LOCAL enable_bitmapscan=off;' if arm=='I'else 'SET LOCAL enable_indexscan=off;'])
        query={'M':h.WSQL,'I':h.WSQL,'V':h.VSQL,'A':h.SQL}[arm]
        out.append('PREPARE z(text,int) AS '+query+';')
        for j in range(n):
            for key in ('alpha','bravo'):
                out.append(f"{d.s.vs._EXPLAIN} EXECUTE z('{key}',1);")
                labels.append([arm,k,key,j])
        out.extend(['DEALLOCATE z;','ROLLBACK;'])
    for k in range(3):
        if k==1:out.append("ROLLBACK PREPARED :'lab';")
        if k==2:out.append("ROLLBACK PREPARED :'later';")
        snapshot(2*k)
        probe(2*k,'M',2)
        probe(2*k,'I',1)
        snapshot(2*k+1)
        for arm in ('M','V','A'):probe(2*k+1,arm,2)
    out+=['DROP TABLE :"lab".acct;','DROP EXTENSION pageinspect;','RESET search_path;','DROP SCHEMA :"lab";']
    return 'CREATE TABLE t (i integer); INSERT INTO t VALUES (1); ANALYZE t;\n','\n'.join(out)+'\n',labels
def script():return render(next(jobs())[1])[1]
def cases():
    for tag,x in t.cases('horizon_pair',jobs,render):
        for part in x['parts']:
            v=part['v'];cat=[];items=[];obs={}
            for (arm,k,key,j),doc in zip(x['labels'],part['plans'],strict=True):
                z=doc['Plan']
                if arm=='catalog':cat.append(z)
                elif arm=='pages':items.append(z)
                else:
                    path,b,n=t.metric(doc)
                    assert n==1 and b>0
                    nodes=list(t.nodes(z))
                    idx=next((a for a in nodes if 'Index Name'in a),None)
                    heap=next((a for a in nodes if a['Node Type']=='Bitmap Heap Scan'),None)
                    obs[k,arm,key,j]=(path,b,z['Total Cost'],idx and idx['Node Type'],idx and idx['Actual Rows'],
                                      heap and heap['Exact Heap Blocks'],heap and t.metric({'Plan':idx})[1])
            yield tag,v,obs,items,cat
def report(xs):
    for tag,v,o,ls,c in xs:
        print(tag,v,all(x==c[0]for x in c),[(len(x['items']),sum(y['dead']for y in x['items']))for x in ls])
        for i in [1,3,5]:
            print(i,[[o[i,a,k,1][:3]for k in ('alpha','bravo')]for a in ('M','V','A')])
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:report(list(cases()))
