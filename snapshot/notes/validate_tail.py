"""Recompute the cached MCV estimates, budgets, version changes and all episode scores."""
from pathlib import Path
from statistics import median
import struct,json,sys
import tail_test as m,tail_hold as f,tail_live as w,tail_stale as s,tail_retain as r
import tail_stress as v,tail_client as cl,tail_change as ch,tail_eval as e,tail_cost as co
import tail_plugin,tail_probe,tail_guard,tail_keep,tail_watch,tail_work,validate_clock as stats
import tail_hidden,tail_invis,tail_physical,tail_final,tail_recheck
h=m.h
def profiles(mod,x,z):
    q=x['params'];n=q['n']
    def num(x):return struct.unpack('f',struct.pack('f',x))[0]
    def answer(k,arm,col):
        d=next(i for i in x['stats'] if i['attname']==col)
        values=x['aux'][col] or []
        freq=[num(f)for f in (d['most_common_freqs'] or [])]
        assert len(values)==len(freq)
        ndv=round(d['n_distinct']*(-n if d['n_distinct']<0 else 1))
        text,id=mod.args(q)[k][0].rsplit(',',1)
        key=text.split("'")[1].ljust(q['width'],'x') if col=='a'else int(id)
        cnt=len(values) if arm in ('packed','full') else min(32,len(values))
        if key in values[:cnt]:return max(1,round(n*freq[values.index(key)]))
        if arm=='range' and cnt<len(values) and not min(values[cnt:])<=key<=max(values[cnt:]):cnt=len(values)
        return max(1,round(n*max(0,1-sum(freq[:cnt]))/max(1,ndv-cnt)))
    memo={}
    for (name,arm,i),seq in z.items():
        for j,u in enumerate(seq):
            if not u.get('mux'):continue
            k=u['k']
            if (k,arm)not in memo:memo[k,arm]=tuple(answer(k,arm,col)for col in ('a','id'))
            assert u['inputs'][:2]==memo[k,arm],(arm,k,u['inputs'],memo[k,arm])
            if arm=='packed':assert u['chosen']==z[name,'full',i][j]['chosen']
    if mod==m and q['variant']=='a_rich':
        assert [memo[k,'packed'][1]for k in 'RPQ']==[1,1466,1465]
        assert [memo[k,'adapt'][1]for k in 'RPQ']==[1388]*3
    for a in ('generic','packed','adapt','full','range'):
        sizes={(u['used'],u['total']) for (_,arm,_),rr in z.items() if arm==a for u in rr}
        assert len(sizes)==1,(a,sizes)
    return len(memo)

def check(mod,size,candidate,refs,paired=False):
    xs=[row[:3]for row in mod.cases()];assert len(xs)==size
    count=sum(len(rr)for _,_,z in xs for rr in z.values())
    nr=sum(u['n'] for _,_,z in xs for rr in z.values() for u in rr)
    rows=list(h.episodes(xs))
    print(mod.__name__,len(xs),count,nr,[(a,round(sum(h.price(d[a])for _,_,d in rows),1))for a in mod.ARMS])
    if mod in (m,f):
        print('profiles',sum(profiles(mod,x,z) for _,x,z in xs))
        print('bytes',[(a,sum(z[next(iter(x['params']['seq'])),a,0][0]['used']for _,x,z in xs)) for a in ('generic','adapt','full','packed','range')])
    if mod in (r,v,e):
        done=[u for _,x,z in xs for (_,a,_),rr in z.items()if a==candidate for u in rr if u['done']]
        assert all(u['b']==0 and u['bp']>0 for u in done)
        print('finished',len(done),max(u['n']for u in done),max(u['bp']for u in done))
    for ref in refs:
        data=[(tag,h.price(d[ref]),h.price(d[candidate]),k)for tag,k,d in rows]
        print(ref,candidate,stats.compare([(tag.split('-')[0]if paired else tag,a,b)for tag,a,b,k in data]),
              min(data,key=lambda d:d[2]/d[1]),max(data,key=lambda d:d[2]/d[1]))
    return size,count

def main():
    for src,locked in [(tail_plugin,m.PLUGIN),(tail_probe,m.PROBE),(tail_guard,s.PLUGIN),(tail_keep,r.PLUGIN),
                       (tail_watch,ch.WATCH),(tail_work,e.PLUGIN)]:
        assert src.fingerprint()==locked['source']==json.loads(Path(src.__file__).with_suffix('.json').read_text())['source']
        assert locked==json.loads(Path(src.__file__).with_suffix('.json').read_text())
    allrows=[check(m,2,'packed',['adapt']),check(f,8,'packed',['adapt'],True),
             check(w,8,'packed',['adapt','full','auto'],True),
             check(s,3,'scaled',['packed']),check(r,3,'keep',['packed']),
             check(v,8,'keep',['packed']),check(cl,8,'keep',['packed','single','scaled','auto']),
             check(e,8,'work',['keep','packed']),check(co,8,'work',['keep','packed','work17','auto'])]
    xs=list(ch.cases());assert len(xs)==8
    for tag,x,z in xs:
        assert all(z[k,'auto',0][0]['origin']=='G'and z[k,'auto',0][0]['generation']==g for k,g in [('stale',6),('new',7)])
        assert z['new','packed',0][0]['xy']==(x['params']['large'],1)
        assert all(a['relfilenode']==b['relfilenode'] and a['bytes']<=b['bytes'] for a,b in zip(x['physical'],x['after'],strict=True))
    for k in ('stale','new'):
        print(k,[(a,sum(h.price([z[k,a,i]for i in range(5)])for _,x,z in xs))for a in ch.ARMS])
    allrows.append((8,sum(len(rr)for _,_,z in xs for rr in z.values())))
    assert tail_physical.fingerprint()==tail_final.PLUGIN['source']
    assert json.loads(Path(tail_physical.__file__).with_suffix('.json').read_text())==tail_final.PLUGIN
    for mod,size in [(tail_hidden,6),(tail_invis,6),(tail_final,8),(tail_recheck,16)]:
        cases=[row[:3]for row in mod.cases()]
        assert len(cases)==size
        allrows.append((size,sum(len(rr)for _,_,z in cases for rr in z.values())))
        for tag,x,z in cases:
            if 'hidden' in x['params']:
                print(mod.__name__,tag,[(a,round(h.price([z['warm_before',a,i]for i in range(7)]),1))for a in x['params']['arms']])
    for a in ('work','packed','auto'):
        print('physical vs',a,stats.compare([(tag,h.price(d[a]),h.price(d['physical']))for tag,k,d in h.episodes(cases[8:])]))
    pool=list(h.episodes(cases[8:]))
    def avg(a):return sum(h.price(d[a])for _,_,d in pool)/(7*len(pool))
    for tag,x,z in cases[:8]:
        if x['params']['hidden']!=25351:continue
        def pressure(a):return h.price([z['warm_before',a,i]for i in range(7)])/5
        for a,b in [('work','physical'),('physical','packed')]:
            delta=avg(b)-avg(a)
            loss=pressure(a)-pressure(b)
            assert delta>0 and loss>0
            print('mixture',tag,a,b,delta,loss,delta/(delta+loss))
    totals=list(map(sum,zip(*allrows)))
    assert totals[0]==100
    print('OK tail, loads and calls',totals)
if __name__=='__main__':main()
