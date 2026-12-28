"""Compare first executions across independent Workbench clusters."""
import csv, json, sys, hashlib
from pathlib import Path
root = Path(sys.argv[1])
rows = {}
for stage,n in [('original',12),('probe',6),('unseen',26),('reference',52),('matched',6)]:
    folder = root/'results'/stage
    raw = (folder/'schedule.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == (folder/'complete').read_text().strip()
    spec = json.loads(raw)
    assert len(spec['queue']) == n
    for i,job in enumerate(spec['queue']):
        d = json.loads((folder/f'{i:04d}.json').read_bytes())
        case,arm,build,rep = job
        assert [d[k] for k in ('case','arm','build','rep')] == job
        assert d['binary_sha'] == spec['binaries'][build]
        assert d['source_sha'] == spec['sql'][case+'-'+arm+'.sql']
        assert d['wb']['status']=='passed'
        group = rows.setdefault((case,arm),{})
        assert build not in group
        group[build] = d

def cost(p):
    return sum(p[a+' '+b+' Blocks'] for a in ('Shared','Local') for b in ('Hit','Read'))
out = csv.writer(sys.stdout,lineterminator='\n')
out.writerow('case updated tids distance route probe switch total compact project compact_path project_path cold'.split())
for (case,arm),g in sorted(rows.items()):
    x,y,z = [g[k] for k in ('countprobe','compact','project')]
    for k in ('source_sha','result','postgres','workbench','config_sha'):
        assert x[k]==y[k]==z[k], (case,k)
    p,u,v = [d['plans']['hot']['Plan'] for d in (x,y,z)]
    c = x['plans']['cold']['Plan']
    assert p['Route']==('V' if p['First TIDs']>1 else 'U')
    assert c['Route']=='U' and c['Actual Rows']==1
    out.writerow([case,arm[-1],p['First TIDs'],p['Endpoint distance'],p['Route'],p['Probe B'],p['Switch B'],cost(p),cost(u),cost(v),u.get('Index Name'),v.get('Index Name'),cost(c)])

