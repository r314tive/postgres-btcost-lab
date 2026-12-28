"""Fresh scratch database only. An isolated GID is reserved for the pin."""
import sys
from pathlib import Path
if __package__:from . import cold_transition as c
else:import cold_transition as c
s=c.s
t=c.t
NAMES=c.NAMES
def jobs():
    key='t002654-base-1'
    yield 'switch',dict(dict(c.jobs())[key],tag='switch',order=NAMES.copy())
HEADER=r"""-- PostgreSQL 20devel 9a96fa1fb5bb, isolated scratch cluster, 8 KiB pages.
-- Run with psql -X -qAt in autocommit. Requires max_prepared_transactions >= 1.
-- This fixture uses a unique prepared transaction. If the run is interrupted,
-- use the GID printed below to roll back that fixture in the same database.
\set ON_ERROR_STOP on
SELECT 1 / ((current_setting('max_prepared_transactions')::int >= 1
   AND current_setting('track_counts')='on')::int) AS prereq \gset
SELECT 'cost_sw_'||pg_backend_pid()||'_'||pg_current_xact_id()::text AS lab \gset
\warn Private prepared transaction :lab
CREATE SCHEMA :"lab";
SET search_path = :"lab", pg_catalog;
"""
COUNTS=r"""SELECT pg_stat_force_next_flush() \gset
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'read',idx_tup_read,'scans',idx_scan,'fetched',idx_tup_fetch,
   'gid',(SELECT count(*)FROM pg_prepared_xacts WHERE gid=:'lab'),
   'dead',(SELECT n_dead_tup FROM pg_stat_all_tables WHERE relid='acct'::regclass))))
FROM pg_stat_all_indexes WHERE indexrelid='acct_u'::regclass;
"""
def render(q):
    setup=c.render(q)[0].replace("'bt_hold'",":'lab'")
    catalog=c.CAT.replace("'public'","current_schema()")
    lines=[HEADER,setup,catalog,COUNTS]
    labels=[['catalog'],['counts']]
    arg=s.arms(dict(q,flip=0))[0]
    for j,key in enumerate(('bitmap','bitmap','release','bitmap','bitmap','plain','bitmap','bitmap')):
        if key=='release':
            lines+=["ROLLBACK PREPARED :'lab';",COUNTS];labels.append(['counts'])
            continue
        lines+=['','-- '+key,'BEGIN;','DROP INDEX acct_ver;',
                'SET LOCAL enable_seqscan = off;',
                'SET LOCAL enable_bitmapscan = off;'if key=='plain'else'SET LOCAL enable_indexscan = off;',
                'SET LOCAL random_page_cost = 1.1;','SET LOCAL plan_cache_mode = force_generic_plan;',
                'PREPARE bt_probe(text,int) AS SELECT * FROM acct WHERE code=$1 AND ver=$2;',
                f"{s.vs._EXPLAIN} EXECUTE bt_probe('{arg[1]}',{arg[2]});",
                'DEALLOCATE bt_probe;','ROLLBACK;',COUNTS]
        labels+=[[key],['counts']]
    lines+=[catalog,'DROP TABLE :"lab".acct;','RESET search_path;','DROP SCHEMA :"lab";']
    labels.append(['catalog'])
    return 'CREATE TABLE t (i integer); INSERT INTO t VALUES (1); ANALYZE t;\n','\n'.join(lines)+'\n',labels
def script():return render(next(jobs())[1])[1]
def cases():
    assert Path(__file__).with_name('cold-switch.sql').read_bytes()==script().encode()
    for tag,x in t.cases('cold_demo',jobs,render):
        for part in x['parts']:
            v=part['v'];records=[];cat=[];prev=None;plan=None
            for (key,),doc in zip(x['labels'],part['plans'],strict=True):
                u=doc['Plan']
                if key=='catalog':cat.append(u)
                elif key=='counts':
                    if plan is not None:
                        path,b,n=t.metric(plan)
                        assert n==1 and path=='acct_u'
                        records.append((plan['Plan']['Node Type'],u['gid'],plan['Plan']['Total Cost'],b,
                                    u['read']-prev['read'],u['dead']))
                        plan=None
                    prev=u
                else:
                    assert u['Node Type']==('Index Scan'if key=='plain'else 'Bitmap Heap Scan')
                    plan=doc
            assert len(cat)==2 and cat[0]==cat[1]
            yield v,records
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        for v,r in cases():print(v,r)
