"""Direct LP_DEAD observation on the disposable b8 database, not used in timings."""
import sys
from pathlib import Path
if __package__:from . import cold_demo as d
else:import cold_demo as d
t=d.t
NAMES=d.NAMES
def jobs():
    _,p=next(d.jobs())
    for pin,plain in [(0,1),(0,0),(1,1),(1,0)]:
        tag='pin%d-i%d'%(pin,plain)
        yield tag,dict(p,tag=tag,pin=pin,plain=plain)
LEAVES=r"""WITH stats AS MATERIALIZED (
 SELECT * FROM bt_multi_page_stats('acct_u',1,-1) WHERE type='l'
), items AS MATERIALIZED (
 SELECT s.blkno, s.dead_items, s.live_items, s.free_size, s.btpo_flags,
        i.itemoffset, i.htid, i.dead, i.data,
        strpos(replace(i.data,' ',''), encode(convert_to(
          'account-code-with-long-name-'||lpad('7',40,'0'),'UTF8'),'hex'))>0 AS hot
 FROM stats s CROSS JOIN LATERAL bt_page_items('acct_u',s.blkno) i
 WHERE i.htid IS NOT NULL AND i.dead IS NOT NULL
), leaves AS (
 SELECT blkno, dead_items, live_items, free_size, btpo_flags,
        count(*) AS entries, count(*) FILTER(WHERE hot) AS chain,
        count(*) FILTER(WHERE dead) AS killed,
        count(*) FILTER(WHERE dead AND hot) AS marked,
        md5(string_agg(itemoffset::text||':'||htid::text||':'||data,',' ORDER BY itemoffset)) AS layout
 FROM items GROUP BY 1,2,3,4,5
)
SELECT json_build_array(json_build_object('Plan',json_build_object(
   'pages',json_agg(row_to_json(leaves) ORDER BY blkno)))) FROM leaves;
"""
def render(p):
    setup,probe,labels=d.render(p)
    probe=probe.replace('SET search_path = :"lab", pg_catalog;',"""SET search_path = :"lab", pg_catalog;
CREATE EXTENSION pageinspect WITH SCHEMA :"lab";""")
    probe=probe.replace('RESET search_path;','DROP EXTENSION pageinspect;\nRESET search_path;')
    if p['pin']:
        release="ROLLBACK PREPARED :'lab';"
        probe=probe.replace(release,'BEGIN; ROLLBACK;').replace('DROP TABLE',release+'\nDROP TABLE')
    if not p['plain']:
        probe=probe.replace('enable_bitmapscan = off','enable_indexscan = off').replace('-- plain','-- bitmap')
        labels=[['bitmap']if k==['plain']else k for k in labels]
    probe=probe.replace(d.COUNTS,d.COUNTS+LEAVES)
    labels=[r for k in labels for r in ([k,['leaves']]if k==['counts']else[k])]
    return setup,probe,labels
def cases():
    for tag,x in t.cases('cold_leaf',jobs,render):
        for part in x['parts']:
            v=part['v'];records=[];cat=[];prev=None;plan=None;pages=[]
            for (key,),doc in zip(x['labels'],part['plans'],strict=True):
                u=doc['Plan']
                if key=='catalog':cat.append(u)
                elif key=='leaves':pages.append(u['pages'])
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
            yield tag,v,records,pages
def script():return render(next(jobs())[1])[1]
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:
        for tag,v,r,z in cases():
            print(tag,v,[(a[3],a[4])for a in r],len(z[0]),*[sum(p[k]for p in z[0])for k in ('entries','chain')],
                  [(sum(p['killed']for p in ps),sum(p['marked']for p in ps))for ps in z])
