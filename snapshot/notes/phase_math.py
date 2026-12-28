"""Validate entire predicted paths and distinguish mathematical vs root-only input."""
from collections import Counter
import gzip,json
if __package__:
    from . import phase_path as p,phase_trace,phase_bound as f,phase_price as price,phase_hold as h
else:import phase_path as p,phase_trace,phase_bound as f,phase_price as price,phase_hold as h
def traces():
    counts=Counter()
    for tag,x,z,logs in p.cases():
        q=x['params']
        assert list(f.expected_leaves(q['k'],q['per'],q['L']))==x['aux']['leaves']
        counts['loads']+=1
        for k,r in enumerate(q['ranks'],1):
            t=[]
            L=q['L']
            F,S,V=f.predict(q['k'],q['per'],L,r,t)
            counts['rank']+=1
            u=z['btmeter','i',k][0]
            assert (F*L,S,V,1+S+V)==(u['forced2'],u['search'],u['pages'],u['b'])
            for n,((j,g,mode,acc),row) in enumerate(zip(t,logs[k],strict=True)):
                fields=dict(zip(phase_trace.FIELDS,row,strict=True))
                assert (j+1+int(j>=2),int(mode=='seek'),g+1,int(mode=='check'))==tuple(fields[i] for i in ('blk','first','pre','behind'))
                change=(F if n+1==V else t[n+1][3])-acc
                assert change==fields['forced'] and fields['F']==change*L
                counts[mode]+=1
                counts['visits']+=1
                counts['abort']+=fields['prim']==2
                counts['forced']+=change
            if q['per']==348 and q['k']<=5 and r==1:
                assert F==0
                counts['fixed']+=1
        for part in x['parts']:
            if part['v']!='btphases':continue
            for (arm,k,i,meter),doc in zip(x['labels'],part['plans'],strict=True):
                if i==-1 and meter:
                    counts['cold']+=1
                    counts['partial']+=sum(y[18] for y in doc['Plan'][1])!=1
    print('trace per distinct position',dict(counts))
    assert (counts['loads'],counts['rank'],counts['visits'],counts['fixed'])==(18,144,3361,3)
    return counts
def old():
    for series in (f.SERIES,('phase_hold',)):
        cnt=Counter()
        for mod in series:
            for path in f.EVIDENCE.glob(mod+'-*.json.gz'):
                x=json.loads(gzip.decompress(path.read_bytes()))
                pivots=[(a,b or None) for a,b,*w in x['aux']['leaves'][1:]]
                cnt['loads']+=1
                for tag,K,G,L,k,nom,r,(F,S,V,b)in f.replay(path):
                    cnt['mislabeled']+=nom!=r
                    cnt['ranks']+=1
                    assert f.predict(K,G,L,r)==(F,S,V) and 1+S+V==b
                    if G>=L:assert f.closed(K,G,L,r)==F
                    root=price.predict(pivots,f.ID0+43*(1+K*r))
                    if root is None:cnt['abstain']+=1
                    else:
                        assert root==(F,S,V)
                        cnt['exact']+=1
                    cnt['old miss']+=max(0,b-2*S-2)!=F
                    cnt['max diff']=max(cnt['max diff'],L*abs(max(0,b-2*S-2)-F))
        print(series,dict(cnt))
        assert (cnt['ranks'],cnt['exact'],cnt['abstain'])==((472,440,32) if series==f.SERIES else (208,158,50))
def main():
    old()
    traces()
    assert len(list(h.series(h.cases())))==208
if __name__=='__main__':main()
