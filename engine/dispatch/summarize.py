from pathlib import Path
import timing,json,hashlib,statistics,sys,csv
root=Path(sys.argv[1])
out=csv.writer(sys.stdout,lineterminator='\n')
out.writerow('case key n fixedu fixedv plain mcv gain_vs_plain_pct route veto'.split())
for stage in sys.argv[2:]:
    home=root/'results'/stage
    raw=(home/'schedule.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest()==(home/'complete').read_text().strip()
    spec=json.loads(raw)
    groups={}
    for i,job in enumerate(spec['queue']):
        d=json.loads((home/f'{i:04d}.json').read_bytes())
        case,arm,b,rep=job
        assert [d[k] for k in ('case','arm','build','rep')]==job
        assert d['binary_sha']==spec['binaries'][b] and d['wb']['status']=='passed'
        assert d['source_sha']==spec['sql'][case+'-'+arm+'.sql']
        bench=d['catalog']['steps']['bench']
        for k,t in timing.means(bench).items():
            plan=d['plans']['hot' if k==7 else 'cold']['Plan']
            v=plan.get('Route')=='V' or plan.get('Index Name')=='acct_ver'
            assert (b!='fixedu' or not v) and (b!='fixedv' or v)
            for batch in bench['batches']:
                if batch['key']==k:
                    assert (batch['v_scans']>0)==v
                    assert (batch['u_scans']>0)==(b!='fixedv')
            groups.setdefault((case,k),{}).setdefault(b,[]).append((t,v,plan.get('MCV veto')))
    for (case,k),g in sorted(groups.items()):
        assert all(len(a)==spec['reps'] for a in g.values())
        times=[statistics.median(x[0] for x in g[b]) for b in ('fixedu','fixedv','plain','mcv')]
        (v,veto),={x[1:] for x in g['mcv']}
        out.writerow([case,k,spec['reps'],*[round(t,3) for t in times],round(100*(1-times[3]/times[2]),1),'V' if v else 'U',veto])
