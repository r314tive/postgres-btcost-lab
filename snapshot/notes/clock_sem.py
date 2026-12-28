"""Verify every visible heap TID against ordered seq scan output on the same snapshot."""
from collections import Counter
import sys
if __package__:
    from . import clock_train as s,clock_data as d
else:
    import clock_train as s,clock_data as d
t=s.t
NAMES=['base','btpack','btbatch']
def jobs():
    for tag,q in d.jobs():
        if q['case'] in (3,4,5,8):
            yield tag,dict(q,order=NAMES if q['case']%2 else NAMES[::-1],suite='sem')
def render(q):
    load=d.fixture(q)+r"""
UPDATE t SET pad=upper(pad) WHERE substring(pad,8,1)='3';
DELETE FROM t WHERE substring(pad,8,1)='4';
UPDATE t SET a=NULL WHERE substring(pad,8,1)='6';
BEGIN;
DELETE FROM t WHERE substring(pad,8,1)='9';
UPDATE t SET id=0 WHERE substring(pad,8,1)='8';
ROLLBACK;
"""
    a,b,c,e=[d._text(j,q['width']) for j in (71,83,59,97)]
    x,y,z,l=[d._id(j)for j in (71,83,59,97)]
    conds={'first':f'a={a}','posted':f'a={c}','nullable':'a IS NULL',
           'skip':f'id={x}','saop':f'a IN ({a},{b},{b},NULL,{e})',
           'unions':f'a={a} OR id={y}',
           'mixed':f'(a={e} AND id={z}) OR (id IN ({x},{y},{y}) AND a={c})',
           'rare':f'a={e} AND id={l}','both':f'a={a} AND id={x}',
           'keys':f'tenant_id IN (1,3,7,1) AND id IN ({y},{x},{z},{x})',
           'range':f'a>={a} AND a<{e}',
           'none':f'id=0'}
    sql=['BEGIN ISOLATION LEVEL REPEATABLE READ;',
         'SET LOCAL max_parallel_workers_per_gather=0;',
         'SET LOCAL enable_indexscan=off;','SET LOCAL enable_indexonlyscan=off;']
    labels=[]
    for name,cond in conds.items():
        cmd="SELECT json_build_array(json_build_object('Plan',json_build_object('rows',array_agg(ctid ORDER BY ctid)))) FROM t WHERE "+cond+';'
        for mem in (0,64,16384):
            sql += [f"SET LOCAL work_mem='{mem or 16384}kB';",
                    'SET LOCAL enable_bitmapscan='+('on;' if mem else 'off;'),
                    'SET LOCAL enable_seqscan='+('off;' if mem else 'on;')]
            sql += [s.c.pt.ld.EXPLAIN+cmd,cmd]
            labels += [[name,mem,'explain'],[name,mem,'rows']]
    sql+=['ROLLBACK;']
    return load,'\n'.join(sql)+'\n',labels
def verify():
    stat=Counter()
    for tag,x in t.cases('clock_sem',jobs,render):
        ctl={}
        for part in x['parts']:
            v=part['v']
            for (name,mem,what),doc in zip(x['labels'],part['plans'],strict=True):
                if what=='explain':
                    nodes=list(t.nodes(doc['Plan']))
                    kind='Bitmap Heap Scan' if mem else 'Seq Scan'
                    [heap]=[r for r in nodes if r['Node Type']==kind]
                    for node in nodes:
                        if node['Node Type'] in ['BitmapAnd','BitmapOr']:stat[node['Node Type']]+=1
                    if mem:
                        stat['bitmap']+=1
                        stat['lossy']+=heap['Lossy Heap Blocks']>0
                        stat['rechecked']+=heap.get('Rows Removed by Index Recheck',0)>0
                    else:stat['seq']+=1
                    continue
                rows=doc['Plan']['rows'] or []
                assert len(rows)==len(set(rows))==heap['Actual Rows']
                if not mem:ctl.setdefault(name,rows)
                assert rows==ctl[name],(tag,v,name,mem)
                if mem:stat['tids']+=len(rows)
                if name=='none':assert not rows
    print('Visible TIDs',dict(stat))
    assert stat['bitmap']==288 and min(stat[k]for k in ('BitmapOr','rechecked','lossy'))>0
    return stat
if __name__=='__main__':
    if '--guest'in sys.argv:t.guest(jobs,render)
    else:verify()
