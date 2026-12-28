"""Additional validation and mixture results from the printed tables."""
import json,csv,statistics as st
from pathlib import Path
from analyze import pct
def getcsv(d,f):
    with (d/f).open() as fp:return list(csv.DictReader(fp))
def mixture(d,stage,b):
    from report import change
    data=json.loads((d/(stage+'-mix.json')).read_bytes())
    vals=data['by_total_percentage_points'][b]
    desc=[]
    add=desc.append
    add('Для шести сценариев перебраны все 46 656 распределений долей из измеренной сетки. Число запросов на каждый сценарий одинаково. Допускается, что длинные цепочки чаще встречаются в одних сценариях, чем в других. Экономия относится к той же комбинации долей на чистом PostgreSQL.\n')
    add('| Общая доля | Худшее сочетание | Доли равны | Лучшее сочетание | Число сочетаний |')
    add('|---:|---:|---:|---:|---:|')
    for p in (5,10,25,50):
        v=vals[str(6*p)]
        add('| '+str(p)+'% | '+' | '.join(change(v[z]) for z in ('worst','equal','best'))+' | '+str(v['n'])+' |')
    v=vals['60']
    def options(key):
        return ', '.join(c+' '+str(x)+'%' for c,x in zip(data['order'],v[key]) if x)
    add('\nДля общей доли 10% худшее размещение — '+options('worst_pct')+'. Лучшее — '+options('best_pct')+'. В остальных сценариях нет запросов к длинным цепочкам. Это границы комбинаций замеренных медиан. Они не являются доверительными интервалами.\n')
    return '\n'.join(desc)
def followup(d,rows):
    from report import num,change,labels
    desc=[]
    add=desc.append
    if (d/'kstream-mix.json').exists():
        add('### Почему средней доли мало · kstream\n')
        add(mixture(d,'kstream','kproof'))
        stream=getcsv(d,'stream.csv')
        def rate(c):
            return float(next(r['bypass_U_pct'] for r in stream if r['build']=='kproof' and int(r['pct'])==100 and r['case']==c))
        add('При запросах только к горячим ключам в rare пропущено '+num(rate('rare'),2)+'% поисков U, а в dual — '+num(rate('dual'),2)+'%. Чередование двух значений вытесняет их из единственной позиции памяти. Ускорение при одном повторяющемся значении нельзя переносить на множество разных значений.\n')
    if (d/'kmixed.csv').exists():
        add('### Стоимость обёртки в потоке запросов · kmixed\n')
        stream=getcsv(d,'kmixed.csv')
        add('Те же шесть SQL и шесть новых раундов. Лёгкая обёртка передаёт слот готового дочернего узла. Упрощённое правило задаёт U ≥ 384 и V ≤ 128 и так же проверяет продолжение. Все три модификации ограничивают повторное использование решения.\n')
        add('| Горячие ключи | PostgreSQL | Проверка продолжения | Лёгкая обёртка | Два ограничения | Экономия лёгкой обёртки |')
        add('|---:|---:|---:|---:|---:|---:|')
        for q in (0,5,10,25,50,100):
            vals=[st.mean(float(r['us']) for r in stream if int(r['pct'])==q and r['build']==b) for b in ('native','kproof','kfast','ksimple')]
            add('| '+str(q)+'% | '+' | '.join(num(v) for v in vals)+' | '+change(pct(vals[0],vals[2]))+' |')
        add('')
        add(mixture(d,'kmixed','kfast'))
    if (d/'kwire.csv').exists():
        wire=getcsv(d,'kwire.csv')
        meta=getcsv(d,'kwire-plans.csv')
        add('### Сколько получает клиент · kwire\n')
        add('Десять сценариев по шесть кластеров на сборку. Клиент libpq открывает один Unix-сокет на отдельном кластере Workbench. Одинаковый SQL выполняется с разными именами подготовленных запросов. Измеряется синхронное исполнение с передачей параметров и проверкой каждой строки. В одном режиме каждый запрос выполняется в своей транзакции. Во втором в замер блока входят BEGIN и COMMIT на 160 запросов. На каждое условие и каждое плечо приходится четыре блока. Подключение, PREPARE и прогрев вне таймера.\n')
        auto=[r for r in meta if r['mode']=='auto' and r['build']=='kauto']
        used=[r for r in auto if r['choice']!='unwrapped']
        add('При автоматическом выборе плана экспериментальный узел обнаружен в '+str(len(used))+' из '+str(len(auto))+' прогретых планов kauto. Число исполнений общих планов с включённым выбором по счётчикам — '+str(sum(int(r['probe_generic']) for r in auto))+', индивидуальных — '+str(sum(int(r['probe_custom']) for r in auto))+'. Счётчики включают прогрев и EXPLAIN.\n')
        add('Справа две проверки выгоды. Парное сравнение использует медиану разностей внутри одного соединения, затем среднее по сценариям. Независимое сравнение использует медианы на двух отдельных сборках. A/A показывает разницу между двумя названиями одного запроса без патча.\n')
        add('| План | Запросов в транзакции | Доля 7 | Чистый PG, мкс | kauto, мкс | Парная экономия | К чистому PG | A/A |')
        add('|---|---:|---:|---:|---:|---:|---:|---:|')
        for mode,txt in [('generic','Общий')]:
            for tx in (0,1):
                for weight in (0,10,50,100):
                    def avg(b,col):
                        return st.mean(float(x[col]) for x in wire if x['build']==b and x['mode']==mode and int(x['tx'])==tx and int(x['pct'])==weight)
                    def paired(b):
                        return -100*avg(b,'paired_delta_us')/avg(b,'reference_us')
                    base=avg('native','tested_us')
                    test=avg('kauto','tested_us')
                    add(f"| {txt} | {160 if tx else 1} | {weight}% | {num(base)} | {num(test)} | {change(paired('kauto'))} | {change(pct(base,test))} | {change(paired('native'))} |")
        add('')
        add('При оценке эффекта в несколько процентов стоит сопоставить A/A и обе оценки выигрыша. Близость к уровню A/A или расхождение знаков оставляют вывод о преимуществе открытым. Результат ограничен локальным синхронным клиентом и этой виртуальной машиной.\n')
    return '\n'.join(desc)
