"""Retrospective path classification on the held-out cost frontier."""
import statistics as st
from phases import save
from evidence import require
import linear,fit
from analyze import pct

def inspect(rows,out,model):
    point=linear.train(model)
    raw=[]
    policies=('kcache','ksmall','kline')
    for r in rows:
        if r['stage']!='kfrontier' or r['key']!=7:continue
        vs=r['variants']
        native=vs['native']
        paid=vs['ksmall']
        u,v=paid['u'],paid['v']
        require(all(vs[b]['u']==u for b in policies),r['case'])
        rec=dict(case=r['case'],u=u,v=v,eligible=int(paid['path']=='V'),native_us=native['us'],simple_us=paid['us'])
        for b in policies:
            rec[b+'_route']=vs[b]['path']
            rec[b+'_reason']=vs[b]['decision']
            rec[b+'_us']=vs[b]['us']
            require(vs[b]['v'] in (-1,v),(r['case'],b,v,vs[b]['v']))
        if rec['eligible']:
            i,j=fit.cell(u,v)
            rec['wilson_bp']=model['grid'][i][j]
            rec['line_us']=linear.lower(point,u,v)/1e6
            rec['observed_us']=native['us']-paid['us']
            rec['observed_gain']=pct(native['us'],paid['us'])
            rec['wins5_in_four']=sum(b<.95*a for a,b in zip(native['raw'],paid['raw']))
            rec['label']=int(paid['us']<.95*native['us'])
            require((rec['kcache_route']=='V')==(rec['wilson_bp']>=model['threshold']),rec)
            require((rec['kline_route']=='V')==linear.admit(point,u,v),rec)
        else:
            require(all(rec[b+'_route']=='U' for b in policies),rec)
            for k in ('wilson_bp','line_us','observed_us','observed_gain','wins5_in_four','label'):
                rec[k]=None
        raw.append(rec)
    require(len(raw)==24,'new decisions')
    save(out,'frontier-candidates.csv',raw)
    eligible=[r for r in raw if r['eligible']]
    stats=[]
    for b in policies:
        for subset,screen in [('all',lambda r:True),('at_least_three_agree',lambda r:r['wins5_in_four']!=2)]:
            group=[r for r in eligible if screen(r)]
            accept=[r for r in group if r[b+'_route']=='V']
            reject=[r for r in group if r[b+'_route']=='U']
            def count(z,f):return sum(f(r) for r in z)
            stats.append(dict(build=b,subset=subset,eligible=len(group),accepted=len(accept),
                wins5=count(accept,lambda r:r['label']),accepted_losses5=count(accept,lambda r:r['observed_gain']<=-5),
                missed_wins5=count(reject,lambda r:r['label']),avoided_losses5=count(reject,lambda r:r['observed_gain']<=-5),
                neutral_accepted=count(accept,lambda r:r['observed_gain']>-5 and not r['label']),
                neutral_rejected=count(reject,lambda r:r['observed_gain']>-5 and not r['label']),
                paid_then_abstained=count(reject,lambda r:r[b+'_reason']=='abstain after V'),
                reference_us=st.mean(r['native_us'] for r in group),
                best_observed_us=st.mean(min(r['native_us'],r['simple_us']) for r in group),
                actual_us=st.mean(r[b+'_us'] for r in group)))
    save(out,'frontier-decisions.csv',stats)
    return stats

def report(d):
    from secondary import getcsv
    from report import labels,num
    rows=getcsv(d,'frontier-decisions.csv')
    cases=getcsv(d,'frontier-candidates.csv')
    eligible=[r for r in cases if r['eligible']=='1']
    tied=sum(int(r['wins5_in_four'])==2 for r in eligible)
    text=['### Какие переходы отсеяли правила · kfrontier\n']
    add=text.append
    add('В '+str(len(eligible))+' из 24 историй ksmall действительно перешёл на V с оплатой обоих пакетов и прочих проверок. В остальных нет замеренной альтернативы в этой серии. В таблице победа означает, что медианное время ksmall сократилось более чем на 5% относительно PostgreSQL. Поражение означает рост как минимум на 5%. Метка для всех правил берётся из одной и той же пары ksmall и PostgreSQL. Время правила — его собственный замер со всеми расходами. Группы с малой разницей не попадают в победы и поражения.\n')
    add('| Правило | Выбрано V | Побед среди выбранных | Поражений среди выбранных | Побед упущено | Поражений избегнуто | Оплата V и отказ | Время правила |')
    add('|---|---:|---:|---:|---:|---:|---:|---:|')
    for r in rows:
        if r['subset']!='all':continue
        add('| '+labels[r['build']]+' | '+' | '.join(r[x] for x in ('accepted','wins5','accepted_losses5','missed_wins5','avoided_losses5','paid_then_abstained'))+' | '+num(float(r['actual_us']))+' |')
    add('')
    add('В '+str(tied)+' случаях при раздельной проверке четырёх раундов метка делится поровну. В frontier-decisions.csv также есть срез без этих споров. Указанная доля успехов не является вероятностью будущих выигрышей. Случаи с зафиксированной альтернативой могут отличаться от всей нагрузки. Итоги включают отказ после уже оплаченной пробы, поэтому одних правильных классификаций для экономии недостаточно.\n')
    return '\n'.join(text)
