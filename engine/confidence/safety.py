"""Verify enabled opt-in control cases, exact saved SQL, and separate TAP summaries."""
import re,json,sys,csv
from pathlib import Path
import evidence as ev
from evidence import require

def upstream(tap):
    b=Path(tap).read_bytes()
    ids=[int(x) for x in re.findall(rb'^ok (\d+)\s',b,re.M)]
    require(ids==list(range(1,244)) and not re.search(rb'^not ok ',b,re.M),tap)
    require(b'1..243\n# All 243 tests passed.' in b,tap)
    return dict(n=len(ids),sha256=ev.digest(b))

def check(root,out,*,extra_checks=()):
    inputs={}
    records=[]
    tests={}
    tracks=[('kassertions','core.tap'),('kchecks',None),('kfastassert','auto.tap'),('klimitchecks',None),('klimitassert','limit.tap'),('kpoolcheck',None),('kplusassert','plus.tap')]
    tracks.extend((s,None) for s in extra_checks)
    for stage,tap in tracks:
        d=Path(root)/'results'/stage
        if not d.exists():continue
        s=json.loads((d/'schedule.json').read_bytes())
        if tap:tests[tap]=upstream(tap)
        extra=stage in extra_checks or stage in ('klimitchecks','klimitassert','kpoolcheck','kplusassert')
        require(len(s['sql'])==(24 if extra else 19) and s['reps']==1,stage)
        for i,(c,a,b,q) in enumerate(s['queue']):
            r=json.loads((d/f'{i:04d}.json').read_bytes())
            steps=r['catalog']['steps']
            plans=[r['plans']['hot']['Plan']]+[x['Plan'] for k,x in sorted(steps.items()) if k.startswith('again')]
            inputs.setdefault((c,a),[]).append((stage,b,r['source_sha']))
            paths=''.join(ev.route(p) for p in plans)
            reasons=[p.get('Decision','unwrapped') for p in plans]
            if extra and c in ('early','late','decoy','flat','next'):
                absent=steps['absent'][0]['Plan']
                require(absent['Actual Rows']==0 and absent['Actual Loops']==1,(stage,c,b,'nonempty'))
                if b not in ('native','kpool'):
                    if c in ('early','late','decoy'):
                        require(paths=='U' and reasons==['V work limit'],(c,b,paths,reasons))
                        require(absent['Decision']=='V work limit' and absent['Route']=='U',(c,b,'absent'))
                    if c=='flat':require(paths=='V',(c,b))
                    if c=='next':require(paths=='U' and reasons==['extra V batch'],(c,b,paths,reasons))
                else:require(paths=='U' and reasons==['unwrapped'],(c,b,paths,reasons))
            elif b in ('native','kpool'):
                require(set(paths)=={'U'} or c.startswith('kaudit'),(stage,c,b,paths))
            elif c.startswith('kverify'):
                name=c[7:]
                require(len(plans)==(35 if name=='high' else 11),c)
                if name in ('grow','self'):
                    require(paths=='V'+'U'*10 and reasons[1]=='abstain after V',(stage,c,b,paths))
                if name=='high':
                    require(paths=='U'*35 and reasons[0]==reasons[32]=='abstain after V' and
                            reasons[1:32]==['recent negative evidence']*31,(stage,c,b))
                if name=='steady':
                    require(paths=='V'*11 and reasons[1:8]==['bounded reuse V']*7 and reasons[8]=='confident V',(stage,c,b,paths))
                if name in ('skip','othercommit','rollback'):
                    require(reasons[1]!='bounded reuse V',(stage,c,b))
            elif c.startswith('kaudit'):
                for idx,p in steps['pages'].items():
                    require(p['leaf_pages']==p['items']['leaves'],(c,idx))
            elif c.startswith('kpair'):
                allowed=('extra V batch','V work limit') if c=='kpairmultiple' else ('confident V',)
                require(reasons[0] in allowed,(c,b,reasons))
            else:raise ValueError(c)
            records.append(dict(stage=stage,case=c,arm=a,build=b,paths=paths,decisions=reasons,
                     first_v=plans[0].get('V TIDs'),first_cost=ev.cost(plans[0]),
                     absent=steps['absent'][0]['Plan'].get('Decision','unwrapped') if 'absent' in steps else None))
    if inputs:
        require(len(inputs) in (19,24) and all(len({x[2] for x in v})==1 for v in inputs.values()),'mixed verification set')
        (Path(out)/'checks.json').write_bytes((json.dumps(dict(tap=tests,cases=records),indent=1)+'\n').encode())
        print('Checked controls',len(records),'TAP',tests)
if __name__=='__main__':check(*sys.argv[1:])
