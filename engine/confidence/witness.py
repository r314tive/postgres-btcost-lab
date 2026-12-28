"""Verify non-identifiability under the named finite observation map."""
import json,collections,sys
from pathlib import Path
from evidence import require
def witness(root,out):
    base=Path(root)/'results/kpair'
    spec=json.loads((base/'schedule.json').read_bytes())
    grouped=collections.defaultdict(list)
    for i,(case,arm,b,rep) in enumerate(spec['queue']):
        d=json.loads((base/f'{i:04d}.json').read_bytes())
        if b not in ('kgate','kguard','kproof','klease'):continue
        p=d['plans']['hot']['Plan']
        u,v=p['Plans']
        sig={field:p.get(field) for field in ('First TIDs','V TIDs','Endpoint distance','Probe B','Confidence bp')}
        for index,node in [('u',u),('v',v)]:
            for field in ('Index Cond','Filter','Index Name','Total Cost','Plan Rows'):
                sig[index+' '+field]=node[field]
        s=d['catalog']['steps']
        trace=dict(case=case,build=b,rep=rep,features=sig,readstate=s['readstate'],route=p['Route'],
                   decision=p['Decision'],searches=v.get('Index Searches'),switch=p['Switch B'])
        if b=='klease':
            rates=[x['v_tids']/s['bench']['n'] for x in s['bench']['batches'] if x['key']==7]
            require(len(set(rates))==1,trace)
            trace['consumed']=rates[0]
        grouped[b].append(trace)
    def canon(x):return json.dumps(x,sort_keys=True)
    records=[x for g in grouped.values() for x in g]
    for b,g in grouped.items():
        require(len(g)==2*spec['reps'],b)
    require(set(grouped)=={'kgate','kguard','kproof','klease'} and len(records)==48, 'wrong treatments')
    require(len({canon(x['features']) for x in records})==1,'feature split')
    require(len({canon(x['readstate']) for x in records})==1,'state split')
    require({x['searches'] for x in grouped['klease']}=={2},'search count')
    require(all(x['features']['Confidence bp']==7008 for x in records),'score changed')
    if (Path(root)/'results/kpages').exists():
        check=Path(root)/'results/kpages'
        bycase={'single':(10,1),'multiple':(510,64)}
        for j,(c,a,b,q) in enumerate(json.loads((check/'schedule.json').read_bytes())['queue']):
            steps=json.loads((check/f'{j:04d}.json').read_bytes())['catalog']['steps']
            require((steps['truth']['v7'],steps['truth']['prefixes'])==bycase[c],c+' physical control')
    require({x['case']:x['route'] for x in grouped['kproof']}=={'single':'V','multiple':'U'},'direction')
    require(all(x['decision']==('extra V batch' if x['case']=='multiple' else 'confident V') for x in grouped['kproof']),'failed second batch')
    require(all(x['route']=='V' for x in grouped['klease']),'inconsistent lease')
    require(all(x['consumed']==(10 if x['case']=='single' else 510) for x in grouped['klease']),'different TID totals')
    varied={k:sorted({x['readstate'][k] for x in records}) for k in records[0]['readstate']}
    result=dict(n=len(records),features=records[0]['features'],readstate=varied,
                distinct_states=len({canon(x['readstate']) for x in records}),
                index_searches=sorted({x['searches'] for x in grouped['klease']}),
                extra_probe_buffers=sorted({x['switch'] for x in grouped['kproof']}))
    print(result)
    (Path(out)/'witness.json').write_bytes((json.dumps(result,indent=1)+'\n').encode())
if __name__=='__main__':witness(*sys.argv[1:])
