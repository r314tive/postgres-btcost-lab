from pathlib import Path
import json,sys,observed,csv
from report import labels
d=Path(sys.argv[1])
rows=json.loads((d/'measurements.json').read_bytes())
for r in rows:
    for key,v in r['variants'].items():
        r['variants'][key]={k:v[k] for k in ('us','once','path')}
def js(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
trace=d/'pristine-leaves.json'
if not trace.exists():trace=d/'leaves.json'
pages=json.loads(trace.read_bytes()) if trace.exists() else {}
budget=json.loads((d/'training-cost.json').read_bytes())['total_s'] if (d/'training-cost.json').exists() else None
life=[]
if (d/'khorizon-summary.csv').exists():
    with (d/'khorizon-summary.csv').open() as f:
        life=[{k:(v if k in ('mode','build') else float(v)) for k,v in x.items() if k in
            ('mode','key','n','build','total','with_connect','execute','generic','base_total','base_with_connect','base_execute','gain_low','gain_high','connect_gain_low','connect_gain_high','execute_gain_low','execute_gain_high',
             'pool_total','pool_with_connect','pool_execute','pool_gain_low','pool_gain_high',
             'pool_connect_gain_low','pool_connect_gain_high','pool_execute_gain_low','pool_execute_gain_high')}
            for x in csv.DictReader(f)]
pairs=[]
if (d/'deployment-pairs.csv').exists():
    with (d/'deployment-pairs.csv').open() as f:
        pairs=[[x['mode'],int(x['pct']),x['build'],x['other'],float(x['us']),int(x['slope']),x['shares']] for x in csv.DictReader(f)]
s=Path('viewer.template.html').read_text(encoding='utf8')
Path(sys.argv[2]).write_bytes(s.replace('DATA_PLACEHOLDER',js(rows)).replace('LABEL_PLACEHOLDER',js({**labels,'kcache':'Четыре позиции и лимит'})).replace('OBSERVED_PLACEHOLDER',js(observed.data(d))).replace('PAGES_PLACEHOLDER',js(pages)).replace('LIFE_PLACEHOLDER',js(life)).replace('BUDGET_PLACEHOLDER',js(budget)).replace('PAIR_PLACEHOLDER',js(pairs)).encode())
