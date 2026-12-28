"""Verify route sequences after changes in the same generic plan."""
from pathlib import Path
import json,csv,sys
import evidence as ev
from evidence import require
def check(root,stage='kchange'):
    root=Path(root)
    folder=root/'results'/stage
    raw=(folder/'schedule.json').read_bytes()
    require(ev.digest(raw)==(folder/'complete').read_text().strip(),'incomplete')
    s=json.loads(raw)
    out=[]
    for i,job in enumerate(s['queue']):
        c,a,b,rep=job
        d=json.loads((folder/f'{i:04d}.json').read_bytes())
        require([d[k] for k in ('case','arm','build','rep')]==job,job)
        require(d['source_sha']==s['sql'][c+'-'+a+'.sql'] and d['binary_sha']==s['binaries'][b] and d['wb']['status']=='passed',job)
        require(d['result']=={'pins':0,'keys':[[1,'7',7,'x'],[1,'8',8,'x']]},job)
        steps=d['catalog']['steps']
        pp=[d['plans']['hot']['Plan']]+[steps['again%02d'%j]['Plan'] for j in range(34 if c=='high' else 10)]
        seq=''.join(ev.route(p) for p in pp)
        reasons=[p.get('Decision','unwrapped') for p in pp]
        scans=[sum(ch.get('Index Searches',0) for ch in p.get('Plans',[p])) for p in pp]
        if b=='native':
            require(set(seq)=={'U'},job)
        if b in ('kmemory','klease','kproof') and c=='high':
            require(reasons[0]==reasons[32]=='abstain after V' and reasons[1:32]==['recent negative evidence']*31,'wrong backoff')
        if b in ('klease','kproof') and c in ('grow','self','skip','othercommit','rollback'):
            require(reasons[1]!='bounded reuse V',(c,reasons))
        out.append(dict(case=c,build=b,sequence=seq,buffers=[ev.cost(p) for p in pp],
                        searches=scans,reasons=reasons,u=[p.get('First TIDs') for p in pp],v=[p.get('V TIDs') for p in pp]))
    return out
if __name__=='__main__':
    rows=check(sys.argv[1])
    target=Path(sys.argv[2])
    target.mkdir(exist_ok=True,parents=True)
    (target/'transitions.json').write_bytes((json.dumps(rows,indent=1)+'\n').encode())
    for r in rows:
        if r['build'] in ('klease','kmemory'):
            print(r['case'],r['build'],r['sequence'],r['buffers'][:4],r['reasons'][1],r['reasons'].count('bounded reuse V'))
