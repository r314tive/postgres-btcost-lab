"""Summary for leaf-trace diagnostics, bounded probes, and multiple hot bindings."""
from pathlib import Path
import statistics as st,csv,json
from secondary import getcsv
from analyze import pct
def write(d):
    from report import num,change
    text=[]
    add=text.append
    if (d/'leaves.json').exists():
        new=(d/'pristine-leaves.json').exists()
        data=json.loads((d/('pristine-leaves.json' if new else 'leaves.json')).read_bytes())
        add('### Сколько листьев действительно посетил V · '+('kpristine' if new else 'kleaves')+'\n')
        if new:add('Здесь измерены проходы, выполненные до установки диагностических расширений и до подсчёта видимых строк. Для каждой истории проверено точное совпадение исходной части SQL до второго контрольного чтения с ksparse, kpair или klimitchecks. Карту связей между листьями получили уже после этих чтений.\n')
        add('Только диагностические сборки. Трасса записывает номера посещённых страниц в _bt_readpage и вызовы _bt_checkkeys непосредственно из этой функции. Сопоставлены двусторонние ссылки между листьями по pageinspect и счётчики листьев pgstatindex. Последовательность при включённом лимите сверяется с началом соответствующего прохода без лимита. Числа относятся к первой проверке V до получения строк из таблицы.\n')
        add('| История | Совпадений ver | Листьев V | Без лимита, посещено | С лимитом | Проверки ключей до → после | Путь после |')
        add('|---|---:|---:|---:|---:|---:|---|')
        for c,r in sorted(data.items()):
            x,y=[r['profiles'][k] for k in ('kmap','kmapcap')]
            add(f"| {c} | {x['matches']} | {x['leaves']} | {x['leaf_visits']} | {y['leaf_visits']} | {x['tests']} → {y['tests']} | {y['path']} |")
        add('')
        x=data['h20k4096']['profiles']['kmap']
        y=data['h20k4096']['profiles']['kmapcap']
        add('Для 4096 префиксов без ограничения было '+str(x['starts'])+' начала элементарного поиска и '+str(x['hops'])+' переходов по листьям. С ограничением — '+str(y['starts'])+' и '+str(y['hops'])+'. В i20kfresh обновлённая статистика исключает обёртку до запуска. В decoy совпадение ver в начале индекса принадлежит другой строке. Нужная строка находится дальше.\n')
    if (d/'kmany.csv').exists():
        rows=getcsv(d,'kmany.csv')
        add('### Сколько решений хранить · kmany\n')
        add('В одной транзакции чередуются ключи с открытыми конкурентными обновлениями. У каждой записи до семи повторов. Проверяется полное совпадение параметров, индексов и признаков снимка. Обе версии ограничивают работу B-tree. В таблице поток целиком состоит из горячих ключей. Все шесть долей нагрузки находятся в kmany.csv.\n')
        add('| Разных ключей | PG | Одна позиция | Четыре позиции | Пропущено U, одна | Пропущено U, четыре | Экономия четырёх к PG |')
        add('|---:|---:|---:|---:|---:|---:|---:|')
        for n in (1,2,3,4,5,8):
            z={r['build']:r for r in rows if r['case']=='set'+str(n) and int(r['pct'])==100}
            times=[float(z[b]['us']) for b in ('native','kbound','kcache')]
            rates=[float(z[b]['bypass_U_pct']) for b in ('kbound','kcache')]
            add('| '+str(n)+' | '+' | '.join(num(u) for u in times)+' | '+' | '.join(num(u,1)+'%' for u in rates)+' | '+change(pct(times[0],times[2]))+' |')
        add('')
    for stage,b in [('kwire','kauto'),('kwirelimit','kcache')]:
        if not (d/(stage+'-summary.csv')).exists():continue
        rows=getcsv(d,stage+'-summary.csv')
        meta=getcsv(d,stage+'-plans.csv')
        title='защита от продолжения' if stage=='kwire' else 'лимит и четыре позиции'
        add('### Клиент, автоматический режим · '+title+' · '+stage+'\n')
        if stage=='kwirelimit':
            add('Восемь выбранных сценариев и четыре раунда. Здесь есть разреженные префиксы, частое значение после обновления и случай с небольшой ценой V. Состав отличается от kwire. На каждой сборке отдельно проверяется исполнение двух идентичных запросов с разрешённым и отключённым выбором.\n')
        add('| Транзакция | Доля 7 | PG, мкс | Вариант, мкс | К PG | Парная экономия | Интервал парной экономии | A/A | Потерь ≥ 5% |')
        add('|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
        for tx in ('0','1'):
            for q in (0,10,50,100):
                cells={x['build']:x for x in rows if x['tx']==tx and x['mode']=='auto' and int(x['pct'])==q}
                z=cells[b]
                def f(k):return float(z[k])
                add(f"| {160 if tx=='1' else 1} | {q}% | {num(f('native_us'))} | {num(f('tested_us'))} | {change(f('versus_native'))} | {change(f('paired_gain'))} | {change(f('paired_low'))} … {change(f('paired_high'))} | {change(float(cells['native']['paired_gain']))} | {z['lost5']} / {z['scenarios']} |")
        add('')
        add('Первый столбец — запросы на транзакцию. Для интервала 1500 раз повторно выбирались парные раунды внутри каждой истории без изменения её веса. Интервал описывает разброс по фиксированным заданиям. Столбец потерь считает сценарии по парному изменению. Для отдельных сборок и принудительного общего плана полный набор оценок в '+stage+'-summary.csv.\n')
    return '\n'.join(text)


def phases(d):
    from report import num
    text=[]
    add=text.append
    rows=getcsv(d,'kdiff.csv')
    summary=getcsv(d,'kdiff-summary.csv')
    modes={'sync':'По одному','pipeline':'Конвейер','spi':'Цикл SPI'}
    add('### Один план через три способа вызова · kdiff\n')
    add('На шести повторно выбранных сценариях kwire сравниваем исполнение с включённым и выключенным переключателем kauto в одном сеансе. Для каждой сборки и истории — четыре новых кластера. Везде по 256 запросов на транзакцию. BEGIN и COMMIT вне таймера. Библиотека с измерителями подключена только в диагностических сериях kphase, kdiff и kmechanism. Сумма четырёх стадий исполнителя охватывает запуск, исполнение, завершение и освобождение ресурсов. Время CPU — весь процесс сервера в пределах блока. Счётчики пересекаются и не складываются.\n')
    add('Числа со знаком — изменение в микросекундах на вызов при включении решения, отрицательное означает ускорение. A/A показывает разницу на чистой сборке. Группы с конвейером и SPI показывают время блока, делённое на 256. Это средняя цена, по ней нельзя судить о времени ожидания каждого ответа.\n')
    add('| Ключ | Вызов | Клиент без | Клиент с | Δ клиента | Δ исполнителя | Δ CPU | Δ клиента A/A |')
    add('|---:|---|---:|---:|---:|---:|---:|---:|')
    def item(b,k,m):
        return next(r for r in summary if (r['build'],r['key'],r['mode'])==(b,str(k),m))
    def diff(x):
        return ('+' if float(x)>0 else '')+num(float(x))
    for k in (7,8):
        for m,name in modes.items():
            r=item('kauto',k,m)
            add('| '+str(k)+' | '+name+' | '+' | '.join(num(float(r[f])) for f in ('off_elapsed','on_elapsed'))+' | '+' | '.join(diff(r[f]) for f in ('delta_elapsed','delta_executor','delta_cpu'))+' | '+diff(item('native',k,m)['delta_elapsed'])+' |')
    add('')
    add('По ключу 7 сравниваем отдельно каждую историю. Для синхронного режима приведены поиски U и реально переданные исполнителю TID обоих индексов на запрос при включённом выборе. При проверке первого пакета возможно прочитать U и затем вернуть TID только из V.\n')
    add('| Сценарий | Поисков U | TID U | TID V | Δ по одному | Δ конвейером | Δ SPI | Δ ExecutorRun по одному |')
    add('|---|---:|---:|---:|---:|---:|---:|---:|')
    for case in sorted({r['case'] for r in rows}):
        z={r['mode']:r for r in rows if r['build']=='kauto' and r['case']==case and r['key']=='7'}
        s=z['sync']
        add('| '+case+' | '+' | '.join(num(float(s[f]),3) for f in ('on_u_scans','on_u_tids','on_v_tids'))+' | '+' | '.join(diff(z[m]['delta_elapsed']) for m in modes)+' | '+diff(s['delta_run'])+' |')
    add('')
    return '\n'.join(text)
