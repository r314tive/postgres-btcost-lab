"""Rows exposed by the offline measured-workloads view."""
from pathlib import Path
import csv,json
def attach_limits(d,t,stage,mode):
    f=d/(stage+'-bounds.csv')
    if not f.exists():return
    with f.open() as fp:raw=[r for r in csv.DictReader(fp) if r['baseline']=='native' and r['mode']==mode]
    for v in t['records']:
        v['limits']={r['build']:[float(r['worst_gain']),float(r['best_gain'])] for r in raw if int(r['pct'])==v['hot']}
    t['space']=int(raw[0]['all_distributions'])
    with (d/(stage+'-summary.csv')).open() as fp: summary=list(csv.DictReader(fp))
    if stage=='kperf':
        with f.open() as fp:net=[r for r in csv.DictReader(fp) if r['baseline']=='kpool' and r['mode']==mode]
        for v in t['records']:
            a=next(r for r in net if int(r['pct'])==v['hot'])
            v['limits']['net']=[float(a['worst_gain']),float(a['best_gain'])]
    for v in t['records']:
        v['uncertainty']={}
        for r in summary:
            if int(r['pct'])!=v['hot'] or r['build']=='native':continue
            if stage=='kperf':
                if r['mode']!=mode:continue
                if r['baseline']=='native':key=r['build']
                elif r['baseline']=='kpool' and r['build']=='kplus':key='net'
                else:continue
                lo,hi='low','high'
            else:
                if r['mode']+r['tx']!=mode:continue
                key=r['build']
                lo,hi='vs_low','vs_high'
            v['uncertainty'][key]=[float(r[field]) for field in (lo,hi,'paired_gain','paired_low','paired_high')]
def data(d):
    output=[]
    if (d/'kperf.csv').exists():
        with (d/'kperf.csv').open() as f:raw=list(csv.DictReader(f))
        names=sorted({x['case'] for x in raw})
        for mode,label in [('autocommit','Autocommit'),('sequential','120 sequential'),('pipe8','Pipeline of 8'),('pipe120','Pipeline of 120')]:
            matrix={(r['case'],int(r['pct']),r['build']):float(r['tested_us']) for r in raw if r['mode']==mode}
            records=[dict(hot=q,cases=[dict(case=c,**{b:matrix[c,q,b] for b in ('native','kcache','kpool','kplus')}) for c in names]) for q in (0,10,50,100)]
            title='Storage and selection · '+label
            note='Local libpq in auto mode. Time to receive and check a block divided by 120.'+(' One transaction per call. ' if mode=='autocommit' else ' Includes BEGIN and COMMIT. ')
            output.append(dict(name='kperf_'+mode,label=title,default='kplus',records=records,wire=True,note=note))
            attach_limits(d,output[-1],'kperf',mode)

    for name,title,build in [('kwire','libpq · continuation check','kauto'),('kwirelimit','libpq · limit V','kcache'),('kwireedge','libpq · near the threshold','kline')]:
        if not (d/(name+'.csv')).exists():continue
        with (d/(name+'.csv')).open() as f:raw=list(csv.DictReader(f))
        for mode,tx in [('auto','0'),('auto','1'),('generic','0'),('generic','1')]:
            records=[]
            selected=['native',build] if name!='kwireedge' else ['native','kcache','ksmall','kline']
            options=[x for x in raw if x['mode']==mode and x['tx']==tx]
            names=sorted({x['case'] for x in options})
            for q in (0,10,50,100):
                records.append(dict(hot=q,cases=[dict(
                    case=c,**{b:next(float(x['tested_us']) for x in options if x['build']==b and x['case']==c and int(x['pct'])==q)
                    for b in selected}) for c in names]))
            label=('auto' if mode=='auto' else 'generic plan')+' · '+('one call' if tx=='0' else '160 calls')
            output.append(dict(name=name+'_'+mode+tx,label=title+' · '+label,default=build,records=records,wire=True))
            attach_limits(d,output[-1],name,mode+tx)
    for stage,file,title,build in [('kmixed','kmixed','Mixed keys · lighter wrapper','kfast'),('kstream','stream','Mixed keys · continuation check','kproof'),('kmany','kmany','One to eight updated keys','kcache')]:
        if not (d/(file+'.csv')).exists():continue
        with (d/(file+'.csv')).open() as f:raw=list(csv.DictReader(f))
        names=sorted({x['case'] for x in raw})
        matrix={(x['case'],int(x['pct']),x['build']):float(x['us']) for x in raw}
        builds=sorted({x['build'] for x in raw})
        mix=d/(stage+'-mix.json')
        bounds=json.loads(mix.read_bytes())['by_total_percentage_points'] if mix.exists() else {}
        records=[]
        for q in (0,5,10,25,50,100):
            cases=[dict(case=c,**{b:matrix[c,q,b] for b in builds}) for c in names]
            limits={b:[p[str(6*q)]['worst'],p[str(6*q)]['best']] for b,p in bounds.items()}
            records.append(dict(hot=q,cases=cases,limits=limits))
        output.append(dict(name=stage,label=title,default=build,records=records,wire=False))
    return output
