"""Verify rendered fixtures, raw controls, probe ledgers and paired libpq results."""
from pathlib import Path
from statistics import median
import json
import quota_trial as q,quota_compare as cm,quota_check as ch,quota_client as cl
import quota_hot as hot,quota_hotwire as hw,quota_plain as p,quota_result as r,quota_protocol as pr
import quota_plugin, quota_replay, quota_root
R=Path(__file__).resolve().parents[1]
def main():
    for m,code in [(q,'base'),(cm,'replay'),(r,'shape')]:
        assert m.PLUGIN==json.loads((R/f'notes/tail_q{code}.json').read_bytes())
        assert m.PLUGIN['source']=={'base':quota_plugin,'replay':quota_replay,'shape':quota_root}[code].fingerprint()
    for name in ['btquota','btcount','btspan','btrootrun']:
        assert b'All 243 tests passed' in (R/f'checks/{name}-8-PASS.txt').read_bytes()
        assert (R/f'checks/{name}-32-diff.txt').read_bytes()==(R/'checks/base-32-diff.txt').read_bytes()
    total=0
    for m,num in [(q,5),(cm,5),(ch,8),(cl,8),(hot,6),(hw,6),(p,15),(r,31),(pr,16)]:
        xs=list(m.cases())
        assert len(xs)==num
        total+=num
        n=sum(len(rr)for _,_,z,*_ in xs for rr in z.values())
        print(m.__name__,num,n)
        if m==q:
            print('max counted',[(a,max(u['q'][1]for _,_,z in xs for (_,arm,_),rr in z.items()if arm==a for u in rr))for a in m.ARMS if a[0]in 'qs' and a[1:].isdigit()])
        if m in (cl,hw):
            ep=list(q.h.episodes([row[:3]for row in xs]))
            print('wire',[(a,round(sum(q.h.price(d[a])for _,_,d in ep),1))for a in m.ARMS])
        if m in (p,r):
            triplet={t.split('-')[-1]:(x,z) for t,x,z in xs if t.startswith('native-b8-k7-w160-')}
            def obs(x):
                return (x['stats'],[{k:v for k,v in row.items()if k!='relfilenode'}for row in x['physical']])
            assert all(obs(x)==obs(triplet['pile'][0])for x,z in triplet.values())
            for key,expected in zip(['pile','fan','grow'],[5,17,128]):
                x,z=triplet[key]
                assert z['base',2,'a'][0]['b']==27 and z['base',2,'i'][0]['b']==expected
                assert [z['base',2,u][0]['cost']for u in ('a','i')]==[69.87,758.06]
            if m==r:
                x,z=next((x,z)for t,x,z in xs if t=='fresh-b32-k163-w120-mixed')
                assert x['aux']=={'actual':12850,'shape':'48 21'}
                for v,b,us in [('base',37,26),('btrootrun',25,207)]:
                    u=z[v,2,'native']
                    assert (u[0]['b'],median(i['us']for i in u))==(b,us)
            for stage in (['old','new'] if m==r else ['old']):
                for v in m.NAMES:
                    rr=[(tag,k,z[v,k,'native'],z['base',k,'native'])for tag,x,z in xs if x['params'].get('stage','old')==stage for k in range(1,9)]
                    print(stage,v,len(rr),[sum(median(u[key]for u in w)for _,_,w,_ in rr)for key in ('b','total_b','pe')],
                          sum(w[0]['b']<b[0]['b']for _,_,w,b in rr),sum(w[0]['b']>b[0]['b']for _,_,w,b in rr),
                          max((w[0]['b']/b[0]['b'],t,k)for t,k,w,b in rr))
        if m==pr:
            assert n==10752
            for mode in pr.MODES:
                for order in (0,1,True):
                    prices=lambda v:[pr.prices(z,v,mode,order) for _,_,z,_ in xs]
                    a,b=map(prices,pr.NAMES)
                    print(mode,repr(order),round(sum(a),1),round(sum(b),1),sum(y<x for x,y in zip(a,b)),max((round(y/x,3),row[0])for x,y,row in zip(a,b,xs)))
            print('generic executions per group',sum((cnt for _,_,_,cnt in xs),pr.Counter()))
    print('validated',total)
if __name__=='__main__':main()
