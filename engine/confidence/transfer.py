"""Compare the same six physical histories through server and client timers."""
import statistics as st,sys,json
from pathlib import Path
from phases import save
from evidence import require
from weights import read

def run(out):
    d=Path(out)
    spi={(r['case'],b,str(r['key'])):dict(route=z['path'],warm_us=z['us'])
         for r in json.loads((d/'measurements.json').read_bytes()) if r['stage']=='kfrontier' for b,z in r['variants'].items()}
    wire=read(d/'kwireedge.csv')
    plans=read(d/'kwireedge-plans.csv')
    names=sorted({r['case'] for r in plans})
    require(len(names)==6,'paired histories')
    export=[]
    for b in ('kcache','ksmall','kline'):
        for c in names:
            r=spi[c,b,'7']
            for mode in ('auto','generic'):
                z=[v for v in plans if v['case']==c and v['build']==b and v['mode']==mode]
                require(len(z)==4 and all(t['probe']==r['route'] and t['plain']=='U' for t in z),(b,c,r['route'],z))
                for k,p in [('7','100'),('8','0')]:
                    for tx in ('0','1'):
                        a={x['build']:x for x in wire if (x['mode'],x['tx'],x['case'],x['pct'])==(mode,tx,c,p)}
                        v=a[b]
                        e=dict(case=c,build=b,key=k,mode=mode,tx=tx,first_spi_path=spi[c,b,k]['route'],
                            check_wire_plan_key7=r['route'],base_spi=float(spi[c,'native',k]['warm_us']),
                            test_spi=float(spi[c,b,k]['warm_us']),base_wire=float(a['native']['tested_us']),
                            test_wire=float(v['tested_us']),paired_saving_us=-float(v['paired_delta_us']))
                        for u in ('spi','wire'):
                            orig=e['base_'+u]
                            e[u+'_saving_us']=orig-e['test_'+u]
                            e[u+'_gain']=100*(1-e['test_'+u]/orig)
                        export.append(e)
    save(d,'transfer.csv',export)
    summary=[]
    for b in ('kcache','ksmall','kline'):
        for k in ('7','8'):
            for mode in ('auto','generic'):
                for tx in ('0','1'):
                    v=[r for r in export if (r['build'],r['key'],r['mode'],r['tx'])==(b,k,mode,tx)]
                    require(len(v)==6,b)
                    row=dict(build=b,key=k,mode=mode,tx=tx,scenarios=len(v),v_count=sum(x['first_spi_path']=='V' for x in v))
                    for f in ('base_spi','test_spi','base_wire','test_wire','paired_saving_us'):
                        row[f]=st.mean(x[f] for x in v)
                    for u in ('spi','wire'):
                        row[u+'_gain']=100*(1-row['test_'+u]/row['base_'+u])
                    row['spi_wins5']=sum(x['spi_gain']>=5 for x in v)
                    row['also_wire_wins5']=sum(x['spi_gain']>=5 and x['wire_gain']>=5 for x in v)
                    row['opposite5']=sum(x['spi_gain']>=5 and x['wire_gain']<=-5 for x in v)
                    summary.append(row)
    save(d,'transfer-summary.csv',summary)
    return summary

def note(out):
    from report import labels,change
    rows=read(Path(out)/'transfer-summary.csv')
    result=['### Сохраняется ли ускорение на одних и тех же шести сценариях\n']
    add=result.append
    add('Из kfrontier взяты только шесть историй, которые повторили в kwireedge. На ключе 7 подтверждено совпадение проверяемого пути между SPI и контрольным EXPLAIN клиента во всех раундах. Сопоставлены одинаковые сборки при одинаковом весе этих шести сценариев. Все обращения в строке относятся к ключу 7. В SPI используется общий план внутри транзакции. Для клиентов даны три варианта исполнения. В столбцах экономии контроль — отдельный кластер с исходным PostgreSQL в том же режиме.\n')
    add('| Вариант | Переходов V из 6 | SPI | Общий план, 160 | Авто, 160 | Авто, 1 | Побед в SPI ≥5% | Из них побед ≥5% в авто, 1 | Из них проигрышей в авто, 1 ≥5% |')
    add('|---|---:|---:|---:|---:|---:|---:|---:|---:|')
    for b in ('kcache','ksmall','kline'):
        cells={(r['mode'],r['tx']):r for r in rows if r['build']==b and r['key']=='7'}
        x=cells['auto','0']
        add('| '+labels[b]+' | '+x['v_count']+' | '+change(float(x['spi_gain']))+' | '+
            ' | '.join(change(float(cells[k]['wire_gain'])) for k in [('generic','1'),('auto','1'),('auto','0')])+' | '+
            ' | '.join(x[v] for v in ('spi_wins5','also_wire_wins5','opposite5'))+' |')
    add('')
    add('160 означает одну транзакцию на 160 отдельных синхронных обращений. В автокоммите у каждого обращения собственная транзакция. Группировка по запросам, работа SPI и протокол клиента различаются. Сравнение не разделяет эти причины. В transfer.csv есть парная проверка в одном сеансе и данные о контрольном ключе 8.\n')
    return '\n'.join(result)
if __name__=='__main__':run(sys.argv[1])
