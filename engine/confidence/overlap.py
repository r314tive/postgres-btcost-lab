"""Audit exact workload reuse, including identical history with a different timer."""
from pathlib import Path
import statistics as st
from phases import save
from weights import read
from evidence import digest,require
import sys
MARKER=b'\\echo CASE cold\n\\g'
def catalog(folder,stages):
    visited={}
    programs=set()
    out=[]
    summary=[]
    for name in stages:
        folder_name=name if (folder/name).is_dir() else 'statstime' if name in ('ncheck','ksmoke') else name
        entries=[]
        seen=set()
        for p in sorted((folder/folder_name).glob('*.sql')):
            x=p.read_bytes()
            require(x.count(MARKER)==1,(name,p.name))
            full=digest(x)
            h=digest(x.split(MARKER)[0]+MARKER)
            first,case=visited.setdefault(h,(name,p.name))
            entries.append(dict(stage=name,sql=p.name,full_sha256=full,prefix_sha256=h,first_stage=first,first_sql=case,
                previous_stage=int(first!=name),first_prefix=int(first==name and case==p.name),same_sql_before=int(full in programs)))
            seen.add(h)
            programs.add(full)
        require(entries,name)
        summary.append(dict(stage=name,inputs=len(entries),prefixes=len(seen),first_prefixes=sum(r['first_prefix'] for r in entries),
                     reused=sum(r['previous_stage'] for r in entries),full_repeats=sum(r['same_sql_before'] for r in entries)))
        out+=entries
    return out,summary

def run(root,d):
    d=Path(d)
    timing=sorted(read(d/'experiment_time.csv'),key=lambda v:v['first_workload'])
    folder=Path(root)/'sql'
    if not folder.is_dir():folder=Path(root).parent/'jobs'
    rows,summary=catalog(folder,[x['stage'] for x in timing])
    counts={x['stage']:int(x['sql']) for x in read(d/'runs.csv')}
    require(all(r['inputs']==counts[r['stage']] for r in summary),'SQL prefix inventory')
    save(d,'input-overlap.csv',rows)
    save(d,'input-counts.csv',summary)
    for r in rows:
        stage=r['stage']
        if stage in ('kvalid','kfrontier','klimit'):require(r['first_prefix'],r)
        if stage=='kwireedge':require(r['first_stage']=='kfrontier',r)
        if stage=='kperf':require(r['first_stage'] in ('kperf','kpoolerror','kperftest'),r)
        if stage=='khorizon':require(r['first_stage'] in ('kperf','kpoolerror','kperftest'),r)
    if 'kperf' not in counts:return
    original={r['sql'].split('-')[0] for r in rows if r['stage']=='kperf' and r['first_prefix']}
    require(len(original)==7,original)
    effects=read(d/'kperf-effects.csv')
    records=[]
    for mode in ('autocommit','sequential','pipe8','pipe120'):
        for q in (0,10,50,100):
            for label,flag in (('first',True),('controls',False)):
                z=[r for r in effects if r['mode']==mode and int(r['pct'])==q and (r['case'] in original)==flag]
                row=dict(mode=mode,pct=q,subset=label,n=len(z),cases=' '.join(sorted(r['case'] for r in z)))
                for f in ('memory_only_us','decision_only_us','decision_after_memory_us','joint_us','interaction_us'):
                    row[f]=st.mean(float(r[f]) for r in z)
                records.append(row)
    save(d,'first-use.csv',records)

def note(d):
    from report import num
    d=Path(d)
    rows=read(d/'input-overlap.csv')
    stages=read(d/'input-counts.csv')
    items=['### Which histories ran before?\n']
    add=items.append
    add('I found '+str(len(stages))+' stages with '+str(len(rows))+' input files, '+str(len({r['full_sha256'] for r in rows}))+' distinct SQL bodies and '+str(len({r['prefix_sha256'] for r in rows}))+' different prefixes through the second control EXPLAIN. The prefix covers setup, updates and the control read. I compare bytes. Replacing a timer later in the script leaves the same history. Different SQL can still create similar physical states.\n')
    add('All kvalid, klimit and kfrontier prefixes first appeared in those stages. One kheld case ran in kwarm, two kproofset cases in kspot. All six kwireedge inputs deliberately repeat kfrontier. See input-overlap.csv.\n')
    if (d/'first-use.csv').exists():
        add('Five kperf histories had run during error checks or an assertion-enabled client test. Seven first ran in kperf. I compare the added saving in µs from selection on two builds with the same storage. The groups differ in composition.\n')
        rows=read(d/'first-use.csv')
        add('| Protocol | Key 7 | Seven new | Five previously used |')
        add('|---|---:|---:|---:|')
        for mode,txt in [('autocommit','Autocommit'),('pipe120','Pipeline of 120')]:
            for q in (10,100):
                a={t['subset']:t for t in rows if t['mode']==mode and int(t['pct'])==q}
                add('| '+txt+' | '+str(q)+'% | '+' | '.join(num(float(a[key]['decision_after_memory_us']),3) for key in ('first','controls'))+' |')
        add('')
    return '\n'.join(items)
if __name__=='__main__':run(*sys.argv[1:])
