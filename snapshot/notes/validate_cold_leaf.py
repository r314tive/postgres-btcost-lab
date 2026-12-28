"""Verify the marked items on every page, including both negative controls."""
from pathlib import Path
import cold_leaf as s
def check():
    assert Path(__file__).with_name('cold-leaf.sql').read_bytes()==s.script().encode()
    assert len(list(s.jobs()))==4
    for tag,v,r,z in s.cases():
        p=dict(s.jobs())[tag]
        change=p['plain'] and not p['pin']
        assert len(z)==9 and len(r)==7
        assert [x[1]for x in r]==[1,1]+[p['pin']]*5
        assert [x[3]for x in r]==[113,113,113 if p['pin']else 114,113]+([160,50,50]if change else [113]*3)
        assert [x[4]for x in r]==[4399]*5+([1,1]if change else[4399,4399])
        # n_dead_tup is an estimate. It is constant within each intervention,
        # but the 3500 rows removed by the initial VACUUM count in six runs.
        assert {x[5]for x in r}==({4398}if v=='base'and p['plain']else{7898})
        for j,ps in enumerate(z):
            marked=change and j>=6
            assert len(ps)==50 and len({x['blkno']for x in ps})==50
            assert sum(x['entries']for x in ps)==4449
            assert sum(x['chain']for x in ps)==4399 and sum(bool(x['chain'])for x in ps)==48
            assert sum(x['killed']for x in ps)==(4398 if marked else 0)
            assert sum(x['killed']>0 for x in ps)==(48 if marked else 0)
            for x,y in zip(z[0],ps,strict=True):
                assert all(x[k]==y[k]for k in ('blkno','entries','free_size','chain','layout'))
                assert y['killed']==y['dead_items']==y['marked']<=y['chain']
                assert x['live_items']==y['live_items']+y['killed']
                assert y['btpo_flags']==(65 if y['marked']else 1)
    for tag,x in s.t.cases('cold_leaf',s.jobs,s.render):
        for part in x['parts']:
            plans=[e for key,e in zip(x['labels'],part['plans'],strict=True)if key==['bitmap']]
            for i,doc in enumerate(plans):
                z=doc['Plan'];c,=z['Plans']
                assert c['Node Type']=='Bitmap Index Scan' and s.t.metric({'Plan':c})[1]==49
                clean=tag=='pin0-i1' and i>=4
                assert z['Exact Heap Blocks']==(1 if clean else 64) and z['Lossy Heap Blocks']==0
                assert c['Actual Rows']==(1 if clean else 4399)
                assert z['Total Cost']==(3.59 if part['v']=='base'else 12.24)
    print('OK 56 plans, 72 snapshots x 50 leaves. 4398 LP_DEAD on 48 leaves only after release + plain.')
if __name__=='__main__':check()
