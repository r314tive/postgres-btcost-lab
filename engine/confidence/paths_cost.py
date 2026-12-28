"""Post-hoc attribution. The plan shown before timing is a diagnostic grouping."""
import statistics as st
from phases import save
from weights import read
from pathlib import Path
from evidence import require

def crossing(u,v):
    """Weights of V histories giving strictly positive savings, with endpoints noted."""
    if min(u,v)>0:return 'any',None
    if max(u,v)<=0:return 'none',None
    return ('above' if v>u else 'below'),-u/(v-u)*100

def table(d):
    d=Path(d)
    routes=read(d/'kperf-plans.csv')
    raw=read(d/'kperf.csv')
    data={(x['mode'],int(x['pct']),x['case'],x['build']):x for x in raw}
    require(len(data)==len(raw)==4*4*12*4,'client data')
    classes={}
    for c in sorted({x['case'] for x in routes}):
        temp=[x for x in routes if x['case']==c and x['build'] in ('kplus','kcache')]
        options={r['path'] for r in temp}
        require(len(temp)==8 and options<={'U','V'},(c,options))
        classes[c]=next(iter(options)) if len(options)==1 else 'mixed'
    out=[]
    for mode in ('autocommit','sequential','pipe8','pipe120'):
        for q in (0,10,50,100):
            for build,ref in [('kcache','native'),('kplus','kpool'),('kplus','native')]:
                for method in ('separate','paired'):
                    if method=='paired' and (build,ref)==('kplus','native'):continue
                    a={}
                    for c in classes:
                        test=data[mode,q,c,build]
                        base=data[mode,q,c,ref]
                        a[c]=float(base['tested_us'])-float(test['tested_us']) if method=='separate' else -float(test['paired_delta_us'])
                    info=dict(mode=mode,pct=q,build=build,baseline=ref if method=='separate' else build+'_off',
                              method=method,overall_us=st.mean(a.values()))
                    for j in ('U','V','mixed'):
                        z=[c for c in classes if classes[c]==j]
                        info[j+'_n']=len(z)
                        info[j+'_cases']=' '.join(z)
                        info[j+'_us']=st.mean(a[c] for c in z) if z else None
                    if info['mixed_n']==0 and min(info['V_n'],info['U_n'])>0:
                        t,x=crossing(info['U_us'],info['V_us'])
                        require(abs(info['U_n']*info['U_us']+info['V_n']*info['V_us']-len(classes)*info['overall_us'])<1e-8,info)
                    else:t,x='undefined',None
                    info.update(savings_if_V_weight=t,tie_pct=x)
                    out.append(info)
    save(d,'kperf-paths.csv',out)
    return out

def report(d):
    from report import num
    from costreport import TITLE
    vals=read(Path(d)/'kperf-paths.csv')
    item=vals[0]
    lines=['### What does it cost to stay on U? kperf\n']
    add=lines.append
    add('I grouped histories by a separate EXPLAIN for key 7 before timing. On both selecting builds across all four rounds, '+item['U_n']+' histories kept U and '+item['V_n']+' chose V. Mixed observations accounted for '+item['mixed_n']+' histories. These are mean µs saved per call going from kpool to kplus with reuse on both sides.\n')
    add('| Mode | Key 7 | Kept U | Chose V | All | When selection saves time |')
    add('|---|---:|---:|---:|---:|---|')
    for r in vals:
        if r['build']!='kplus' or r['baseline']!='kpool' or int(r['pct']) not in (10,100):continue
        bound=r['savings_if_V_weight']
        if bound in ('above','below'):
            rule='V histories '+('>' if bound=='above' else '<')+' '+num(float(r['tie_pct']),1)+'%'
        else:rule=dict(any='Both groups',none='Neither group',undefined='Undetermined')[bound]
        add('| '+TITLE[r['mode']]+' | '+r['pct']+'% | '+' | '.join(num(float(r[k]),3) if r[k] else '—' for k in ('U_us','V_us','overall_us'))+' | '+rule+' |')
    add('')
    add('The V share counts calls to histories where this choice was observed on key 7. Histories have equal weight within each group. This share differs from the fraction of requests for key 7. The condition uses two group means. The timer logs no per-call paths. Group membership may itself cost time to learn. See kperf-paths.csv for the paired check.\n')
    return '\n'.join(lines)
if __name__=='__main__':
    import sys
    table(sys.argv[1])
