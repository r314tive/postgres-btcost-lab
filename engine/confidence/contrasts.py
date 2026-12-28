"""Factorial contrasts, matched block orders and A/A sensitivity. Offline only."""
import random
from itertools import product
from pathlib import Path
from statistics import median, fmean
from allocperf import BUILDS, MODES, SHARES, read
from evidence import require
from weights import read as rows
from phases import save

ORDER=(0,1,1,0,1,0,0,1)
STATS=('stock','pooled','interaction','aa','paired','adjusted','ab','ba')

def matched(xs):
    """Eight blocks per protocol in a cluster. Pairs have identical key orders."""
    require(tuple(r[2] for r in xs)==ORDER,'paired block order')
    v=[r[3] for r in xs]
    ab=((v[0]-v[1])+(v[6]-v[7]))/2
    ba=((v[3]-v[2])+(v[5]-v[4]))/2
    return (fmean(v[j] for j in (1,2,4,7)), (ab+ba)/2, ab, ba)

def contrast(block):
    """One history. Medians use four matched rounds for each binary."""
    n,c,p,j=block
    t0,t1,t2,t3=(median(x[0] for x in z) for z in block)
    regular=t0-t1
    pooled=t2-t3
    aa=median(x[1] for x in p)
    paired=median(x[1] for x in j)
    adjusted=[median(x[i] for x in j)-median(x[i] for x in p) for i in (2,3)]
    return (regular,pooled,pooled-regular,aa,paired,paired-aa,*adjusted)

def interval(data,rng,draws=2000):
    # For 4 rounds resampled 4 times there are just 35 distinct multiplicity vectors.
    draws4=[tuple(sorted(code)) for code in product(range(4),repeat=4)]
    codes=sorted(set(draws4))
    dist=[]
    for block in data:
        val={idx:contrast([[b[i] for i in idx] for b in block]) for idx in codes}
        dist.append([val[idx] for idx in draws4])
    rates=[[] for _ in STATS]
    for _ in range(draws):
        v=[rng.choice(bank) for bank in dist]
        for i,col in enumerate(zip(*v)):
            rates[i].append(fmean(col))
    lows,highs=int(draws*.025),int(draws*.975)
    for col in rates:col.sort()
    return [(v[lows],v[highs]) for v in rates]

def run(root,out):
    d=Path(out)
    ref={(r['case'],r['mode'],int(r['pct'])):r for r in rows(d/'kperf-effects.csv')}
    data={}
    for (c,a,b,q),r in read(root,'kperf'):
        raw=r['catalog']['steps']['perf']['batches']
        for m,mode in enumerate(MODES):
            for pct in SHARES:
                data[mode,pct,c,b,q]=matched([v for v in raw if v[:2]==[m,pct]])
    names=sorted({key[2] for key in data})
    require(len(names)==12 and len(data)==12*4*4*4*4,'factorial')
    rng=random.Random(274153)
    result=[]
    units=[]
    for mode in MODES:
        for pct in SHARES:
            slices=[[[data[mode,pct,c,b,q] for q in range(4)] for b in BUILDS] for c in names]
            stats=[contrast(t) for t in slices]
            for c,values in zip(names,stats):
                r=ref[c,mode,pct]
                for i,field in enumerate(('decision_only_us','decision_after_memory_us','interaction_us')):
                    require(abs(float(r[field])-values[i])<1e-8,(mode,c,pct,field))
                units.append(dict(case=c,mode=mode,pct=pct,**dict(zip(STATS,values))))
            ranges=interval(slices,rng)
            item=dict(mode=mode,pct=pct)
            for key,vals,(lo,hi) in zip(STATS,zip(*stats),ranges):
                item.update({key:fmean(vals),key+'_low':lo,key+'_high':hi,key+'_positive':sum(v>0 for v in vals)})
            result.append(item)
    save(d,'kperf-contrasts.csv',result)
    save(d,'kperf-contrasts-by-case.csv',units)
    return result

def note(d):
    from costreport import TITLE
    from report import num
    data=rows(Path(d)/'kperf-contrasts.csv')
    lines=['### Как связаны два изменения и влияет ли порядок измерений\n']
    add=lines.append
    add('В каждом сценарии вычислена экономия от выбора с обычным выделением памяти (PG минус kcache) и с повторным использованием блоков (kpool минус kplus). Разница второй и первой оценок показывает взаимодействие в микросекундах. Положительное число означает, что при повторном использовании памяти переключаться выгоднее. Сравнение четырёх сборок не выделяет конкретную функцию, которая за это отвечает.\n')
    add('| Режим | Доля 7 | Обычная память | С повторным использованием | Разница и интервал | Случаев с разницей > 0 |')
    add('|---|---:|---:|---:|---:|---:|')
    def fmt(x):return num(float(x),2)
    def band(r,k):return fmt(r[k])+' ('+fmt(r[k+'_low'])+' … '+fmt(r[k+'_high'])+')'
    for r in data:
        if r['pct'] in ('10','100'):
            add('| '+TITLE[r['mode']]+' | '+r['pct']+'% | '+fmt(r['stock'])+' | '+fmt(r['pooled'])+' | '+band(r,'interaction')+' | '+r['interaction_positive']+' из 12 |')
    add('')
    add('Для дополнительной проверки на kplus сравнили два имени запроса внутри процесса. Из экономии вычли разницу между теми же именами на kpool, где оба запроса используют один и тот же алгоритм. Это проверка чувствительности к систематическому сдвигу. Разные сборки могут иметь разный сдвиг. При разбиении на пары AB и BA сравниваются блоки с одинаковым порядком ключей. A вызывает исходный путь, B включает выбор на kplus. Отдельные таймеры инициализируются для каждого блока из 120 запросов.\n')
    add('| Режим | Доля 7 | Парный эффект | Контроль A/A | После вычитания и интервал | Порядок AB | Порядок BA |')
    add('|---|---:|---:|---:|---:|---:|---:|')
    for r in data:
        if r['mode'] in ('autocommit','pipe120'):
            add('| '+TITLE[r['mode']]+' | '+r['pct']+'% | '+fmt(r['paired'])+' | '+fmt(r['aa'])+' | '+band(r,'adjusted')+' | '+fmt(r['ab'])+' | '+fmt(r['ba'])+' |')
    add('')
    add('Все числа в двух таблицах даны в микросекундах на вызов. Столбцы AB и BA также учитывают свой контроль. Они приведены после отдельных медиан и могут не усредняться точно в общую оценку. Интервалы показывают центральные 95% из 2 000 перевыборок четырёх раундов внутри каждой истории с сохранением соответствия сборок. Порядок долей 0, 10, 50, 100% оставался постоянным. Разбиение AB и BA не проверяет перенос состояния между долями. Полные данные есть в kperf-contrasts.csv и kperf-contrasts-by-case.csv.\n')
    return '\n'.join(lines)
if __name__=='__main__':
    import sys
    run(*sys.argv[1:])
