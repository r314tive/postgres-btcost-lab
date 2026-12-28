"""Check historical and page-inspection controls, kept out of wall timings."""
import csv,json,sys
from pathlib import Path
import evidence as ev
from evidence import require
import analyze
def rows(root,stage,model):
    d=Path(root)/'results'/stage
    raw=(d/'schedule.json').read_bytes()
    require((d/'complete').read_text().strip()==ev.digest(raw),'incomplete')
    s=json.loads(raw)
    for i,job in enumerate(s['queue']):
        r=json.loads((d/f'{i:04d}.json').read_bytes())
        c,a,b,rep=job
        require([r[k] for k in ('case','arm','build','rep')]==job and r['index']==i,job)
        f=c+'-'+a+'.sql'
        require(r['source_sha']==s['sql'][f] and r['binary_sha']==s['binaries'][b] and r['wb']['status']=='passed',job)
        require(not r['result']['pins'] and r['catalog']['pin']==1, job)
        p=r['plans']['hot']['Plan']
        path=ev.route(p)
        if b in ('kgate','kguard') and 'Route' in p:analyze.gate(p,model,b=='kguard')
        steps=r['catalog']['steps']
        if 'pages' in steps:
            for n,x in steps['pages'].items():
                require(x['leaf_pages']==x['items']['leaves'],(n,x))
        yield dict(case=c,arm=a,build=b,rep=rep,path=path,b=ev.cost(p),cold=ev.cost(r['plans']['cold']['Plan']),
            u=p.get('First TIDs'),v=p.get('V TIDs'),decision=p.get('Decision'),
            score=p.get('Confidence bp'),subsequent=[(k, ev.route(v['Plan']),ev.cost(v['Plan'])) for k,v in steps.items() if k.startswith('again')],
            pages=steps.get('pages'),truth=steps.get('truth'),result=r['result'])
def export(root,name,output):
    model=json.loads(Path('model.json').read_bytes())
    allrows=list(rows(root,name,model))
    out=Path(output)
    out.mkdir(exist_ok=True,parents=True)
    (out/(name+'.json')).write_bytes((json.dumps(allrows,indent=1)+'\n').encode())
    with (out/(name+'.csv')).open('w',newline='',encoding='utf8') as f:
        writer=csv.writer(f)
        writer.writerow(['case','arm','build','route','buffers7','buffers8','u','v','reason','score','visible_v7','prefixes','u_postings','u_dead_tids','v_postings','v_dead_tids'])
        for r in allrows:
            values=[r[k] for k in ['case','arm','build','path','b','cold','u','v','decision','score']]
            if r['truth']:
                values.extend([r['truth']['v7'],r['truth']['prefixes']])
                for n in ('acct_u','acct_ver'):
                    t=r['pages'][n]['items']
                    values.extend([t['posting_lists'],t['killed_tids'] or 0])
            writer.writerow(values)
if __name__=='__main__':export(*sys.argv[1:])
