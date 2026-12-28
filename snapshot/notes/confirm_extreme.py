"""Paired replays of the largest ratios to base and to the observed minimum through t002871."""
from pathlib import Path
import json,gzip,sys
from statistics import median
if __package__:from . import cold_repeat as s
else:import cold_repeat as s
NAMES=s.NAMES
DESIGN=[('t002863',8,78,500,0,'held','generic',4),('t002815',32,60,2300,0,'held','generic',4)]
def jobs():
    for tag,q in s.series(DESIGN):
        q['p']['padding']={'t002863':1800,'t002815':78000}[q['source']]
        yield tag,q
def cases():yield from s.cases('confirm_extreme',jobs)
def report(xs):
    for src,*_ in DESIGN:
        runs=[r for r in xs if r[1]['params']['source']==src]
        if not runs:continue
        old=json.loads(gzip.decompress((s.t.ROOT/'records'/(src+'.json.gz')).read_bytes()))
        for _,x,z,st in runs:
            q=x['params']
            assert x['setup']==old['setup']and q['p']==old['params']and old['block']==q['block']
            assert [{k:v for k,v in row.items()if k!='relfilenode'}for row in x['physical']]==old['physical']
            for row,ref in zip(x['stats'],old['stats'],strict=True):
                assert ref['tablename']=='acct' and all(v==row[k]for k,v in ref.items()if k!='tablename')
            assert all(stamp['horizon']==1 for stamp in st.values())
            for i,v in enumerate(q['order']):
                for arm in s.ARMS:
                    for k in ('cold','hot'):
                        rows=z[i,arm,k,'plan']
                        assert len(rows)==8 and len(z[i,arm,k,'wire'])==31
                        assert len({r[:2]for r in rows[1:]})==1
                        if arm!='seq':
                            key=k+(''if arm=='native'else'_force_'+arm)
                            assert rows[1][:2]==s.t.metric(old['plans'][v][key])[:2]
        print(src,len(runs),'replays')
        for k in ('cold','hot'):
            for arm in s.ARMS:
                times={}
                for v in s.NAMES:
                    where=lambda x:[i for i,n in enumerate(x['params']['order']) if n==v]
                    def times_for(x,z):
                        return [median(z[i,arm,k,'wire'])for i in where(x)]
                    a=[times_for(x,z)for _,x,z,m in runs]
                    times[v]=list(map(median,a))
                    _,x,z,_=runs[0]
                    plan=z[where(x)[0],arm,k,'plan'][1]
                    print(k,arm,v,*plan[:3],round(median(y for r in a for y in r),3),
                          [round(median(y),3)for y in zip(*a)])
                if arm=='native':
                    ratios=[a/b for a,b in zip(times['btmiss'],times['base'])]
                    print('btmiss/base',round(median(ratios),5),'wins',sum(x<1 for x in ratios))
                if arm=='u':unique=times['btmiss']
                if arm=='ver':
                    ratios=[a/b for a,b in zip(times['btmiss'],unique)]
                    print('V/U',round(median(ratios),5),'wins',sum(x<1 for x in ratios))
def check_slice():
    if __package__:from . import holdout_review as h
    else:import holdout_review as h
    tests=[r for r in h.load()if r['id']<='t002871']
    pairs=h.usable(tests)
    assert len(tests)==246 and len(pairs)==617
    a,k,z=h.witness(pairs,'base')
    assert (a['id'],k,z['btmiss']['b'],z['base']['b'])==('t002863','cold',10,3)
    a,k,z=max(pairs,key=lambda p:p[2]['btmiss']['regret'])
    assert (a['id'],k,z['btmiss']['b'],z['btmiss']['best'])==('t002815','hot',17,5)
if __name__=='__main__':
    if '--guest'in sys.argv:s.guest(jobs)
    else:
        check_slice();xs=list(cases());report(xs)
        assert len(xs)==12
        print('OK 4608 EXPLAIN, 20736 libpq calls, 17856 timed')
