"""Replay cache decisions, physical routes and independent libpq trials."""
from functools import lru_cache
import math,json
from pathlib import Path
import reuse_train as h,reuse_mux as m,reuse_hold as hold,reuse_order as o
import reuse_effect as ef,reuse_live as live,reuse_wire as wire,reuse_truth as tr
import reuse_test as test,reuse_shift as shift,reuse_probe as probe,reuse_plugin as plug
import reuse_pq as pq,reuse_adapt as adapt,validate_clock as stats,clock_model as w

beta=w.rates()['trace']
def route(x,z):
    pages={i['relname']:i['relpages']for i in x['physical']}
    q=x['params']
    n,T,A,I,b=q['n'],pages['t'],pages['t_a'],pages['t_by_id'],q['block']
    cap=16384*1024//(64 if b==8 else 176)
    @lru_cache(None)
    def pick(mode,f,x,y,D):
        if mode=='mux2':return 1 if x<=y else 2
        z=max(1,round(x*y/n))
        add=mode in shift.EXTRA
        prices=[]
        for j,a in enumerate(m.s.c.CTRL,1):
            cost=w.price(w.proxy(a,(n,T,A,I,D,x,y,z,cap)),beta)
            if add:
                r=x if j in (1,3)else y if j in (2,4)else z
                cost+=f*(1.2*b/8)*(T if j==7 else -T*math.expm1(-r/T))
                if j in (2,4,7) and mode!='io':
                    cost+=.0002*max(0,q['width']-128)*max(0,x+y-n)
            prices.append(cost)
        return prices.index(min(prices))+1
    count=sampled=0
    for (_,mode,_),rr in z.items():
        for u in rr:
            if not u.get('mux'):continue
            f=0
            if mode in shift.EXTRA:
                assert (u['low'],u['high'])==tuple(pick(mode,v,*u['inputs']) for v in (0,1))
                if u['tested']:sampled+=1;f=1-u['hits']/u['tested']
            assert u['chosen']==pick(mode,f,*u['inputs']),(mode,u)
            count+=1
    return count,sampled

def check(mod,size,chosen,refs):
    xs=[row[:3]for row in mod.cases()]
    assert len(xs)==size
    rows=list(h.episodes(xs))
    calls=sum(len(r)for _,_,z in xs for r in z.values())
    print(mod.__name__,calls,'routes',list(map(sum,zip(*(route(x,z)for _,x,z in xs)))))
    for ref in refs:
        data=[(tag,h.price(v[ref]),h.price(v[chosen]),k)for tag,k,v in rows]
        print(ref,chosen,stats.compare([r[:3] for r in data]),max(data,key=lambda r:r[2]/r[1]))
        if size==8:
            print('by pair',stats.compare([(tag.split('-')[0],a,b)for tag,a,b,k in data])[3:10])
    return calls

def main():
    for src,locked in [(probe,h.PLUGIN),(plug,m.PLUGIN),(pq,wire.CLIENT),(adapt,shift.PLUGIN)]:
        assert src.fingerprint()==locked['source']
        assert json.loads(Path(src.__file__).with_suffix('.json').read_text())==locked
    check(h,8,'delay',['auto'])
    check(m,3,'mux7',['auto'])
    check(hold,8,'mux7',['auto','delay'])
    check(wire,8,'mux7',['auto','delay'])
    xs=list(tr.cases());assert len(xs)==8
    tr.report(xs)
    tag,x,z=next(o.cases());o.study(z);route(x,z)
    _,x,z,w=next(ef.cases());ef.study(x,z,w)
    for i in range(9):
        for a in ('auto','discard','analyze','reprepare'):
            assert w['stuck',a,i,'intermediate']['G']==3
            assert w['stuck',a,i,'check']['G']==(0 if a=='reprepare' else 39)
    check(shift,8,'adapt',['mux7'])
    assert check(test,8,'adapt',['auto','delay','mux7','cpu','io'])==23040
    tag,x,z=next(test.cases())
    assert tag=='freshreuse01-b32-w100-k8-n92173-a_rich'
    for mode,path,ts in [('mux7','i',[101,61,50]),('adapt','ai',[712,435,421])]:
        for j,time in zip((2,3,7),ts,strict=True):
            rr=[z['cold_empty',mode,i][j] for i in range(5)]
            assert stats.median(u['pe']for u in rr)==time
            assert all(u['k']=='R'and u['path']==path and u['inputs']==(10807,1388,8) for u in rr)
            assert stats.median(u['root_reads'] for u in rr)==(0 if j>2 else (11 if mode=='mux7' else 53))
            if mode=='adapt':assert all(u['ix'][1][1]==1 for u in rr)
    assert check(live,8,'adapt',['auto','delay','mux7','cpu'])==14400
    print('OK reuse, 61 loads')
if __name__=='__main__':main()
