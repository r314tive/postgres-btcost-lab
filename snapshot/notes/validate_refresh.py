"""Independent summary of the pre-specified ANALYZE comparisons and follow-on stream."""
from collections import Counter
import math
from pathlib import Path
from statistics import median as md
import refresh_compare as s,refresh_fee as fee,refresh_stream as stream,refresh_demo as demo
def compare(xs):
    assert len(xs)==12
    by={}
    for tag,x,z,c,k in xs:
        q=x['params'];j=q['pair'];f=q['fresh']
        assert q['order']==q['order'][::-1] and sorted(q['order'][:4])==sorted(s.NAMES)
        assert len(q['order'])==8 and len(k)==48
        assert all(w[0]==w[1] for w in c.values())
        assert all(k[v,m,y,0]==k[v,m,y,1]for m in s.MODES for y in s.QUERIES for v in s.NAMES)
        assert all(k[v,'auto',y,0] in (0,44)for v in s.NAMES for y in s.QUERIES)
        st=next(r for r in x['stats']if r['attname']=='a')
        assert st['n_distinct']==q['p']['distinct']+5*f
        assert len(st['most_common_freqs'])==st['n_distinct']-f
        assert all(w['reltuples']==(q['p']['n']if f else q['p']['n']//4)for w in x['physical'])
        by[j,f]=x,z,c,k
    for j in range(6):
        a,b=[by[j,f][0]for f in (0,1)]
        assert a['setup']+'ANALYZE t;\n'==b['setup']and a['probe']==b['probe']
        assert [(z['relname'],z['bytes'])for z in a['physical']]==[(z['relname'],z['bytes'])for z in b['physical']]
    print(s.NAMES)
    for f in (0,1):
        for mode in s.MODES:
            obs=[(j,k,y)for j in range(6) for k,*_ in s.keys(by[j,f][0]['params'])for y in s.QUERIES]
            def data(v):
                return [by[j,f][2][v,mode,y,k][0]for j,k,y in obs]
            def time(v,first,last):
                return sum(md(by[j,f][1][v,mode,y,k][first:last])for j,k,y in obs)
            print(f,mode,'B',[sum(a[1]for a in data(v))for v in s.NAMES],
                  't',[round(time(v,0,12),2)for v in s.NAMES])
            for pre,post in [('base','btmissonly'),('project','btmiss')]:
                rows=list(zip(data(pre),data(post)))
                print(pre,post,Counter((a[1]>b[1])-(a[1]<b[1])for a,b in rows),
                     'idx,B,cost,node',[sum(a[i]!=b[i]for a,b in rows)for i in range(4)],
                     'time ratios',[round(time(post,l,r)/time(pre,l,r),4)for l,r in [(0,6),(6,12),(0,12)]])
            assert [a[1]for a in data('btmiss')]==[a[1]for a in data('btmissonly')]
            assert [a[1]for a in data('project')]==[a[1]for a in data('base')]
            if f or mode=='generic':assert data('btmiss')==data('project')
            if f==0 and mode=='auto':
                for j in (3,4):
                    for key in ('absent','bulk'):
                        print(j,key,[(v,by[j,f][2][v,mode,'eq',key][0],md(by[j,f][1][v,mode,'eq',key]))for v in ('project','btmiss')])
    return by
def charge(by):
    evidence=list(fee.cases())
    assert len(evidence)==18
    mismatch=[]
    for j in range(6):
        data=[(x,y)for _,x,y in evidence if x['params']['pair']==j]
        assert len(data)==3
        for x,y in data:
            for i,stage in enumerate(('physical','updated_rel')):
                ref=by[j,i][0]
                assert x['updated_stats'if i else'stats']==ref['stats']
                for a,b in zip(x[stage],ref['physical'],strict=True):
                    for k,u in a.items():
                        if k!='relfilenode'and b[k]!=u:
                            mismatch.append((j,x['params']['rep'],stage,a['relname'],k,u,b[k]))
        def price(f,v):
            x,z,c,u=by[j,f]
            return sum(md(z[v,'auto',k,key])for key,*_ in s.keys(x['params'])for k in s.QUERIES)
        delta=[price(0,v)-price(1,v)for v in ('base','btmiss')]
        cost=md(y for x,y in data)
        print(j,'fee',cost,'delta',[round(a,2)for a in delta],'threshold',
              [math.floor(cost/d)+1 if d>0 else None for d in delta])
    assert mismatch==[(5,1,'updated_rel','t','relallvisible',1,0)]
def timed(by):
    episodes=list(stream.cases())
    assert len(episodes)==36
    table={}
    for tag,x,f,z,clock in episodes:
        q=x['params'];j=q['pair'];v=q['order'][0];a=q['analyze'];k=q['rep']
        assert x['stats']==by[j,0][0]['stats'] and x['updated_stats']==by[j,a][0]['stats']
        assert len(z)==160
        for stmt in ('a','b'):
            early=v=='btmiss'and j in (0,3)
            assert clock[0][stmt]==([5,2]if early else [7,0])
            assert clock[-1][stmt]==([5,1122]if early else[9,1118]if j==0 and a else [1127,0])
        table[j,v,k,a]=[f+sum(z[:n+1])for n in range(len(z))]
    for j in (0,3,4):
        for v in stream.NAMES:
            def at(k,a,n):return table[j,v,k,a][n-1]
            print(j,v,'final ms',[round(md(at(k,a,160)for k in range(3))/1000,3)for a in (0,1)],
                 'sustained from',[next((n for n in range(1,161)if all(at(k,1,i)<at(k,0,i)
                                                   for i in range(n,161))),None)for k in range(3)])
def main():
    by=compare(list(s.cases()))
    charge(by);timed(by)
    demo_obs=list(demo.cases())
    assert len(demo_obs)==112 and all(a==b for *_,a,b in demo_obs)
    for tag,q in demo.jobs():
        assert Path(__file__).with_name('refresh-'+tag+'.sql').read_bytes()==demo.render(q)[1].encode()
    print('OK 12432 plans, 109368 libpq query calls, 36 timed ANALYZE commands')
if __name__=='__main__':main()
