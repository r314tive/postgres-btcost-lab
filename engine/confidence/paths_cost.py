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
    lines=['### Кто оплачивает отказ от смены пути · kperf\n']
    add=lines.append
    add('По отдельному контрольному EXPLAIN для ключа 7 до таймера разделили сценарии на группы. В обеих сборках с переключением и всех четырёх раундах U сохранился на '+item['U_n']+' историях, V выбран на '+item['V_n']+'. Неоднозначных историй — '+item['mixed_n']+'. В таблице показана средняя экономия в мкс на запрос при переходе от kpool к kplus. Во всех сравнениях свободная память используется повторно.\n')
    add('| Режим | Доля 7 | Остался U | Выбран V | Все истории | Когда есть выигрыш |')
    add('|---|---:|---:|---:|---:|---|')
    for r in vals:
        if r['build']!='kplus' or r['baseline']!='kpool' or int(r['pct']) not in (10,100):continue
        bound=r['savings_if_V_weight']
        if bound in ('above','below'):
            rule='Доля историй V '+('>' if bound=='above' else '<')+' '+num(float(r['tie_pct']),1)+'%'
        else:rule=dict(any='В обеих группах',none='Ни в одной группе',undefined='Не определено')[bound]
        add('| '+TITLE[r['mode']]+' | '+r['pct']+'% | '+' | '.join(num(float(r[k]),3) if r[k] else '—' for k in ('U_us','V_us','overall_us'))+' | '+rule+' |')
    add('')
    add('Доля историй V — доля обращений к сценариям с этим наблюдаемым выбором на ключе 7. Внутри каждой группы вес отдельных сценариев одинаков. Это другая величина, чем доля самого ключа 7. Условие рассчитано из средних двух групп. Регистрации маршрута каждого исполнения в этом таймере нет. Данные не дают готового правила, которое могло бы заранее и бесплатно отличать группы. Парная проверка приведена в kperf-paths.csv.\n')
    return '\n'.join(lines)
if __name__=='__main__':
    import sys
    table(sys.argv[1])
