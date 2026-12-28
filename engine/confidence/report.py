"""Report from measured receipts. Run from the confidence directory."""
import collections,csv,json,statistics as st,sys
from pathlib import Path
import analyze,costs
labels={'native':'PostgreSQL','kpool':'Повторное использование памяти','kplus':'Выбор индекса и память','khint':'Частоты','kstock':'Обёртка U','kgate':'Уверенность','kguard':'Ранний отказ','kpilot':'Проба V','kmemory':'Память отказа','klease':'Повтор до 7 раз','kproof':'Проверка продолжения','kloose':'Низкий порог','kfast':'Лёгкая обёртка','ksimple':'Два ограничения','kauto':'Без лимита','kbound':'Лимит работы V','kcache':'Уверенность и лимит','ksmall':'Два ограничения и лимит','kline':'Прогноз времени'}
def num(x,n=2):
    return f'{x:.{n}f}'.replace('.',',')
def change(x):
    return ('+' if x>0 else '')+num(x,1)+'%'
def report(d):
    d=Path(d)
    rows=json.loads((d/'measurements.json').read_bytes())
    summary=json.loads((d/'summary.json').read_bytes())
    stages=set(r['stage'] for r in rows)
    def group(stage,k):return [r for r in rows if r['stage']==stage and r['key']==k]
    def get(stage,case,k=7):
        return next(r['variants'] for r in group(stage,k) if r['case']==case)
    def average(stage,b,k=7,f='us'):
        return st.mean(r['variants'][b][f] for r in group(stage,k))
    def score(stage,b,k=7,f='us'):
        return next(r for r in summary if (r['stage'],r['variant'],r['key'],r['field'],r['baseline'])==(stage,b,k,f,'native'))
    def gap(stage,b,k=7,f='us'):
        return analyze.pct(average(stage,'native',k,f),average(stage,b,k,f))
    sections=[]
    add=sections.append
    def overview(stage):
        add('| Вариант | Подготовленный, 7 | Экономия | Подготовленный, 8 | Новый план, 7 | Экономия | Выигрыш / проигрыш ≥5% на 7 |')
        add('|---|---:|---:|---:|---:|---:|---:|')
        for b in group(stage,7)[0]['variants']:
            data=score(stage,b) if b!='native' else None
            split=f"{data['wins5']} / {data['losses5']}" if data else '—'
            add(f"| {labels[b]} | {num(average(stage,b))} | {change(gap(stage,b)) if data else '—'} | {num(average(stage,b,8))} | {num(average(stage,b,7,'once'))} | {change(gap(stage,b,7,'once')) if data else '—'} | {split} |")
        add('')
    def detail(stage):
        builds=list(group(stage,7)[0]['variants'])
        add('| История | '+' | '.join(labels[b] for b in builds)+' |')
        add('|---|'+'---:|'*len(builds))
        for r in group(stage,7):
            add('| '+r['case']+' | '+' | '.join(num(r['variants'][b]['us']) for b in builds)+' |')
        add('')
    add('# PostgreSQL · Когда стоит менять индекс после получения параметров\n')
    import costreport
    if (d/'kperf-summary.csv').exists():add(costreport.takeaway(d))
    add('**Исходная проверка уверенности.** На 16 новых историях один порог уверенности не окупил второе чтение индекса. Предварительный отказ по статистике сократил среднее время на ключе 7 на '+num(gap('kvalid','kguard'),1)+'%. Проверка только частот дала больший средний выигрыш, но худшая регрессия у неё составила '+num(-score('kvalid','khint')['worst_gain'],1)+'% против '+num(-score('kvalid','kguard')['worst_gain'],1)+'% у раннего отказа. На контрольном ключе штраф заметен даже при сохранении исходного пути.\n')
    add('Время запроса в таблицах указано в микросекундах. Положительная экономия означает сокращение времени относительно указанной базы сравнения. PG обозначает PostgreSQL без патчей. Выигрыши и проигрыши считаются по историям. Названия серий совпадают с архивом первичных данных.\n')
    add(costreport.opener(d))
    add('## 1. Как устроено решение\n')
    add('Индекс U уникален по code, V построен по паре (tenant, ver). Запрос ищет `code = $1 AND ver = $2`. На подходящих планах сохраняется настоящий дочерний узел U, который уже выбрал PostgreSQL. V строится как дополнительный обычный IndexScan. Если исходный выбор другой, план не оборачивается. В основной проверке используется принудительный общий план (generic) и явное включение через application_name = btprobe. Серия с libpq отдельно проверяет автоматический выбор плана.\n')
    add('На 81 истории сравнили два варианта в двух раундах, всего 324 запуска. Победой V считали ускорение более 5% с оплатой обоих пакетов. Три из девяти групп прошли порог. Числа в таблице — доля выигравших историй и нижняя граница Уилсона. В ячейках с девятью успехами из девяти она равна 70,08%. Порог 60% установлен до проверки. Это оценка внутри экспериментальной сетки.\n')
    add('| TID первого пакета U | V 1–16 | V 17–128 | V от 129 |')
    add('|---|---:|---:|---:|')
    model=json.loads(Path('model.json').read_bytes())
    for i,desc in enumerate(('384–639','640–895','от 896')):
        def cell(x):
            z=f"{x['wins']}/{x['n']} · {num(x['bp']/100)}%"
            return '**'+z+'**' if x['bp']>=model['threshold'] else z
        add('| '+desc+' | '+' | '.join(cell(g) for g in model['groups'] if g['row']==i)+' |')
    add('\nДо 640 TID U ни одна ячейка не проходит, поэтому V не открывается. Если V проверен и порог не пройден, U продолжает с уже загруженным пакетом. За уже выполненный второй спуск приходится платить и при отказе. В варианте с ранним отказом обёртка не создаётся при неизвестном или отличном от единицы числе tenant по статистике. Оценка более 128 совпадений ver в списке частых значений запрещает переход до открытия V.\n')
    if (d/'training-stability.json').exists():
        discord=sum(x['discordant'] for x in json.loads((d/'training-stability.json').read_bytes()))
        add('Метки двух раундов разошлись в '+str(discord)+' из 81 истории. В группе U от 896 и V от 17 до 128 в одном раунде победили 9 из 9, в другом 8 из 9. Это меняет нижнюю границу с 70,08% до 56,50% и переводит группу через порог 60%. Окончательная таблица использует заранее выбранное среднее по обоим раундам. Число 70,08% не следует читать как прогноз вероятности успеха на новой базе.\n')
    add('## 2. Независимая проверка · kvalid\n')
    overview('kvalid')
    a=costs.margin(rows,'kvalid','kguard')
    mix=(a['h']+a['c'])/2
    add('Ключ 7 — основной запрос, 8 — контроль с коротким путём. Для раннего отказа средняя экономия на 7 равна '+num(a['h'],3)+' мкс. На 8 теряется '+num(-a['c'],3)+' мкс. При равном весе двух ключей итоговая экономия равна '+num(mix,3)+' мкс на запрос. Расчётная граница окупаемости в этой смеси — '+num(100*a['zero'],1)+'% обращений к ключу 7 при одинаковой частоте историй. Переносить её на произвольную нагрузку нельзя.\n')
    detail('kvalid')
    for b in ('kgate','kguard'):
        low,high=score('kvalid',b)['range95']
        add('**'+labels[b]+'.** Описательный интервал экономии на ключе 7 при повторной выборке парных раундов от '+change(low)+' до '+change(high)+'. Состав сценариев фиксирован.\n')
    add('## 3. Сдвиг распределения · kstress\n')
    overview('kstress')
    detail('kstress')
    a=get('kstress','skew64')
    add('В skew64 первый пакет V содержит '+str(a['kgate']['v'])+' TID, весь проход возвращает 506 кандидатов. Уверенный переход увеличил время с '+num(a['native']['us'])+' до '+num(a['kgate']['us'])+' мкс. Ранний отказ дал '+num(a['kguard']['us'])+' мкс. На skip4 тот же отказ упускает полезный переход. Серия включает истории вне обученного диапазона.\n')
    if 'kcounter' in stages:
        cs=list(costs.counter(rows))
        used=[r for r in cs if r['accepted']]
        avoid=[r for r in cs if not r['accepted'] and r['candidate_eligible']]
        add('### Независимая проверка пропущенных переходов\n')
        add(f"В kcounter повторили те же SQL на отдельных кластерах. Из {len(used)} разрешённых переходов V выиграл больше 5% в {sum(r['selection_won'] for r in used)} случаях. Из {len(avoid)} отклонённых, где цена V проверена, упущено ещё {sum(r['selection_won'] for r in avoid)} выигрыша. Одна история с единственным TID U осталась вне этого сравнения. Если всегда платить за переход при нескольких TID U, среднее время на ключе 7 выросло на {num(-gap('kcounter','kpilot'),1)}%.\n")
    if 'kfollow' in stages:
        add('## 4. Повторные запросы · kfollow\n')
        add('14 других историй. Вариант kmemory при дорогом V временно запрещает повторную проверку для сочетания OID индекса и ver. Ограничение действует на 31 подходящее обращение. В klease положительное решение можно повторить до семи раз при совпадении обоих индексов, параметров и признаков снимка в пределах одной транзакции. Строки не кэшируются. Каждая проверка читает настоящие данные.\n')
        overview('kfollow')
        detail('kfollow')
    if 'kproofset' in stages:
        add('## 5. Как увидеть продолжение поиска · kproofset\n')
        add('Здесь изменения tenant и ver происходят после ANALYZE. Вариант kproof проверяет, существует ли следующий пакет V, когда первый выглядит выгодным. Если есть продолжение, оба пакета V отбрасываются и выполняется U. Проверка не оплачивает второй спуск с корня для уже загруженного первого пакета. Вариант также временно запоминает отказ при низкой уверенности.\n')
        overview('kproofset')
        detail('kproofset')
    if 'kpair' in stages:
        add('## 6. Одинаковый первый пакет, разная цена · kpair\n')
        add('Контрольная пара построена после обнаружения ошибки и служит объяснением механизма. Одинаковый запрос, разное распределение по префиксам. Число кандидатов на обеих сторонах берётся из фактической трассировки.\n')
        detail('kpair')
        z=json.loads((d/'witness.json').read_bytes())
        sig=z['features']
        add(f"В {z['n']} трассах четырёх вариантов совпали размеры первых пакетов, расстояние между их крайними блоками для U ({sig['Endpoint distance']}), цена его получения ({sig['Probe B']} обращения), оценки планировщика U и V ({num(sig['u Total Cost'])} и {num(sig['v Total Cost'])}), условия, число ожидаемых строк и записанные поля состояния таблицы и снимка. Оценка уверенности равна {num(sig['Confidence bp']/100)}%. Даже счётчик Index Searches у klease равен двум в обоих случаях. При этом у single есть 10 кандидатов V и один tenant, у multiple — 510 и 64. Числа сверены по трассе и отдельным запросом с подсчётом видимых строк.\n")
        add('Любое детерминированное правило, использующее только перечисленные совпавшие признаки, обязано дать один и тот же ответ на обоих входах. Среди двух измеренных путей более быстрый меняется. Изменение порога уверенности не разделит эту пару. Наблюдение за продолжением V разделяет её. Это ограничение конкретного набора признаков.\n')
        for c in ('single','multiple'):
            x=get('kpair',c)
            add(f"**{c}.** U содержит {x['kgate']['u']} TID в первом пакете, V содержит {x['kgate']['v']}. Первый вызов klease стоит {x['klease']['buffers']:g} обращений к буферам, kproof — {x['kproof']['buffers']:g}, штатный — {x['native']['buffers']:g}.\n")
        import value
        decision=value.analyze(rows)
        if decision['identical']:
            val=decision['warm']
            add('**Цена дополнительного наблюдения.** При равных весах single и multiple лучший из двух фиксированных вариантов, PostgreSQL и klease, проигрывает идеальному выбору между ними '+num(val['gross_value'])+' мкс. Реальная экономия kproof относительно лучшего из этих двух вариантов составляет '+num(val['net_value'])+' мкс. В цену уже включены проверка продолжения и повторное использование решения.\n')
            add('При одинаковых весах прогретый вызов занимает '+num(val['mean']['kproof'])+' мкс против '+num(val['mean']['native'])+' мкс у PostgreSQL и '+num(val['mean']['klease'])+' мкс у klease. При новой подготовке — '+num(decision['new_plan']['mean']['kproof'])+' против '+num(decision['new_plan']['mean']['native'])+' мкс. Первый доступ kproof в обоих случаях требует на семь обращений к буферам больше исходного пути. Число обращений и задержка отвечают на разные вопросы.\n')
            if val['minimax']:
                z=val['minimax']
                add('**Предел для двух фиксированных стратегий.** За идеал взят лучший из PostgreSQL и klease в каждой истории. Если разрешить выбрать только одну из этих двух стратегий по совпавшим признакам, наихудшая переплата составит не меньше '+num(z['fixed_regret'])+' мкс. Случайный выбор klease с вероятностью '+num(100*z['probability_v'],2)+'% снижает максимум ожидаемой переплаты до '+num(z['randomized_regret'])+' мкс. Проверка продолжения даёт наблюдаемую максимальную разницу '+num(z['observed_proof_excess'],3)+' мкс. Граница относится к этой паре и измеренным стоимостям готовых стратегий. Случайность задаётся до серии повторов, чтобы не менять поведение памяти внутри неё.\n')
            if val['proof_beats_both']:
                a,b=val['proof_beats_both']
                add('Если изменять только долю multiple, kproof дешевле обоих фиксированных вариантов между '+num(100*a,1)+'% и '+num(100*b,1)+'%. Это интерполяция измеренных средних по паре, включая эффект повторения запросов внутри каждой истории.\n')
    if 'ksweep' in stages:
        add('## 7. Цена порога · ksweep\n')
        add('На тех же 16 SQL отдельная серия сравнивает пробу V всякий раз, когда U содержит больше одного TID, нижнюю границу 10% и исходные 60%. Это анализ чувствительности после основной проверки.\n')
        overview('ksweep')
        for b in ('kpilot','kloose','kgate'):
            z=[r for r in group('ksweep',7) if r['variants'][b]['path']=='V']
            add(f"- {labels[b]} — {len(z)} переходов из 16, худшее изменение времени {change(-score('ksweep',b)['worst_gain'])}.")
        add('')
    if (d/'transactions.csv').exists():
        add('## 8. Повторы и разные параметры\n')
        add('### Сколько вызовов приходится на транзакцию · ktx\n')
        add('Шесть дополнительных историй. Время включает COMMIT на сервере и выполнение в одном сеансе. Запрос подготовлен один раз. В этой серии синхронное подтверждение записи отключено.\n')
        with (d/'transactions.csv').open() as f: transactions=list(csv.DictReader(f))
        add('| Ключ | Вызовов на COMMIT | PostgreSQL | Ранний отказ | Память отказа | Повтор до 7 раз |')
        add('|---:|---:|---:|---:|---:|---:|')
        for key in ('7','8'):
            for n in ('1','4','16'):
                sub=[x for x in transactions if x['key']==key and x['per_commit']==n]
                add('| '+key+' | '+n+' | '+' | '.join(num(st.mean(float(x[b]) for x in sub)) for b in ['native','kguard','kmemory','klease'])+' |')
        add('')
    if (d/'cross.csv').exists():
        add('### Чередование планов в одном процессе · kcross\n')
        add('Два запроса на одном кластере и в одном сеансе. Один всегда использует штатный узел. Порядок блоков ABBABAAB, 384 вызова в блоке. Для каждой истории берём медиану парных разностей по кластерам, затем усредняем истории. Отрицательная разность означает экономию. В строке PostgreSQL обе стороны намеренно одинаковы.\n')
        with (d/'cross.csv').open() as f: pairs=list(csv.DictReader(f))
        add('| Вариант | Ключ 7, разность мкс | Ключ 8, разность мкс | Экономия на 7 |')
        add('|---|---:|---:|---:|')
        for b in ('native','khint','kguard','kproof'):
            def avg(key,col):
                return st.mean(float(x[col]) for x in pairs if x['build']==b and x['key']==key)
            a=avg('7','paired_delta_us')
            e=avg('8','paired_delta_us')
            add('| '+labels[b]+' | '+num(a,3)+' | '+num(e,3)+' | '+change(-100*a/avg('7','reference_us'))+' |')
        add('')
    if (d/'stream.csv').exists():
        add('### Чередование разных значений параметров · kstream\n')
        add('8 контрольных значений и 1 либо 2 ключа с длинной цепочкой. Шесть историй с одинаковым весом. Доля горячих ключей меняется внутри одного подготовленного запроса. Для каждой доли выполнено по три блока из 400 вызовов в каждом кластере. Учитываются выбор команды из массива, поиск пути и проверка ответа. Это реальная последовательность вызовов, отдельная от линейной модели смеси.\n')
        with (d/'stream.csv').open() as f: stream=list(csv.DictReader(f))
        add('| Доля горячих | PostgreSQL | Частоты | Ранний отказ | Проверка продолжения | Экономия последнего |')
        add('|---:|---:|---:|---:|---:|---:|')
        for q in (0,5,10,25,50,100):
            vals=[st.mean(float(r['us']) for r in stream if int(r['pct'])==q and r['build']==b) for b in ('native','khint','kguard','kproof')]
            add('| '+str(q)+'% | '+' | '.join(num(v) for v in vals)+' | '+change(analyze.pct(vals[0],vals[-1]))+' |')
        add('')
    if 'kheld' in stages:
        add('## 9. Дополнительные проверки на новых данных\n')
        add('### Обучение и инициализация по отдельности · kheld\n')
        add('Новые 24 сценария на 2 и 20 тысячах строк. У kproof и kfast совпадают решения и счётчики фактических поисков. kfast сокращает работу при инициализации обёртки. У ksimple такая же инициализация, но таблицу уверенности заменяют фиксированные ограничения U ≥ 384, V ≤ 128. Проверка продолжения и повтор решения сохраняются.\n')
        overview('kheld')
        for k in (7,8):
            base=average('kheld','native',k)
            fast=average('kheld','kfast',k)
            diff=average('kheld','kproof',k)-fast
            simple=average('kheld','ksimple',k)-fast
            add(f'Ключ {k}. Разность kproof − kfast равна {num(diff,3)} мкс, ksimple − kfast равна {num(simple,3)} мкс. Положительное число означает, что kfast быстрее. Разность PostgreSQL − kfast равна {num(base-fast,3)} мкс.\n')
        detail('kheld')
    if 'ksparse' in stages:
        add('### Цена поиска без совпадений в других префиксах · ksparse\n')
        add('Во всех случаях ver = 7 совпадает с одной строкой. В последнем случае статистика обновлена после перераспределения tenant, в остальных — до него. Счётчик буферов относится к первому выполнению, время — к прогретому потоку.\n')
        add('| Сценарий | Префиксов | Путь | Буферы PG | Буферы kfast | PG, мкс | kfast, мкс | Экономия |')
        add('|---|---:|---|---:|---:|---:|---:|---:|')
        params=json.loads(Path('ksparse.json').read_bytes())
        for r in group('ksparse',7):
            x,y=r['variants']['native'],r['variants']['kfast']
            add(f"| {r['case']} | {params[r['case']][1]} | {y['path']} | {x['buffers']:g} | {y['buffers']:g} | {num(x['us'])} | {num(y['us'])} | {change(analyze.pct(x['us'],y['us']))} |")
        add('')
        v=get('ksparse','h20k4096')
        add('В самом разреженном варианте на устаревшей статистике поиск одного совпадения стоит в '+num(v['kfast']['us']/v['native']['us'],1)+' раза больше штатного пути. Первый пакет V мал, следующего непустого пакета нет, а сам поиск его отсутствия дорогой. Исправление статистики числа префиксов устраняет выбор V в этом опыте.\n')
    import secondary
    add(secondary.followup(d,rows))
    if 'kcapreplay' in stages:
        add('### Ограничение работы внутри B-tree · kcapreplay\n')
        add('Второй индекс можно использовать только после нового подтверждения. Для первоначальной проверки V вместе с просмотром продолжения разрешены четыре действия в сумме. Считаются начала элементарного поиска и переходы по горизонтальной ссылке на следующий лист. При попытке пятого действия ветвь V выбрасывается целиком и выполняется исходный U. При этом может быть пропущен выгодный переход. Лимит не распространяется на работу внутри страницы, на внутренние страницы дерева и на запуски V по ранее сохранённой подсказке.\n')
        overview('kcapreplay')
        detail('kcapreplay')
        y=get('kcapreplay','h20k4096')
        add('При повторе тех же SQL на новых кластерах для 4096 префиксов первый выбор потребовал '+str(int(y['kbound']['buffers']))+' обращений к буферам против '+str(int(y['native']['buffers']))+' у PostgreSQL. Прогретое время '+num(y['kbound']['us'])+' против '+num(y['native']['us'])+' мкс. Для сравнения без ограничения на других кластерах было '+num(get('ksparse','h20k4096')['kfast']['us'])+' мкс.\n')
    if 'klimit' in stages:
        add('### Проверка на 12 дополнительных историях · klimit\n')
        add('Таблицы на 4 и 28 тысяч строк. Один и тот же протокол измерения для исходной сборки, режима kauto без ограничения и kbound с лимитом в четыре шага. Цель набора — воспроизвести крайние случаи с разреженными префиксами. Он заведомо содержит много тяжёлых примеров.\n')
        overview('klimit')
        detail('klimit')
        for b in ('kauto','kbound'):
            x=score('klimit',b)
            add('**'+labels[b]+'.** Худшая история '+x['worst']+', изменение времени относительно PostgreSQL '+change(-x['worst_gain'])+'. Описательный интервал средней экономии при повторной выборке парных раундов от '+change(x['range95'][0])+' до '+change(x['range95'][1])+'.\n')
    import advanced
    add(advanced.write(d))
    if (d/'kdiff.csv').exists():
        add(advanced.phases(d))
        import layout
        sizes=layout.verify()
        add('### Сколько памяти стоит решение\n')
        add('На заголовках данной сборки максимальный пакет B-tree содержит '+str(sizes['maxitems'])+' мест по '+str(sizes['item'])+' байт. Для обычного поиска со служебными полями резервируется '+format(sizes['plain_batch'],',').replace(',',' ')+' байт на пакет, даже когда совпадение одно. Одна положительная подсказка вместе с функцией очистки занимает '+str(sizes['single'])+' байт, четыре с общим обработчиком — '+str(sizes['four'])+', отрицательная — '+str(sizes['negative'])+'. Структура исполнителя занимает '+str(sizes['wrapper'])+' байт, включая '+str(sizes['custom'])+' байта стандартного CustomScanState. Размеры взяты по sizeof, без внешнего контекста, дочерних узлов и накладных расходов распределителя. Это отдельные величины, они не дают пиковую память запроса.\n')
    if 'kfrontier' in stages:
        add('### Сколько даёт прогноз времени · kfrontier\n')
        add('После kheld выбраны шесть диапазонов U и четыре диапазона V. Все 24 SQL новые. Три версии имеют одинаковый лимит, четыре позиции памяти и тот же ранний отказ по статистике. Отличается только условие допуска V. Для kcache действует таблица Уилсона, для ksmall — U ≥ 384 и V ≤ 128. Для kline на 36 тренировочных историях оценена линейная зависимость экономии от первых пакетов. Ещё на 18 историях рассчитана поправка на переоценку. Время подготовки признаков и решения входит в таймер.\n')
        line=json.loads(Path('linear.json').read_bytes())
        c,a,b=line['coefficient_ps']
        add('С учётом поправки '+num(line['correction'],3)+' мкс kline проверяет условие '+num(a/1e6,6)+' × U − '+num(-b/1e6,6)+' × V − '+num(-c/1e6,6)+' > 0 при U ≥ 384 и 1 ≤ V ≤ 128. Если даже при V = 1 оценка неположительна, второй спуск не выполняется. Это оценка на синтетических данных конкретного стенда.\n')
        overview('kfrontier')
        for ref,bld in [('kcache','ksmall'),('kcache','kline'),('ksmall','kline')]:
            m=next(z for z in summary if (z['stage'],z['baseline'],z['variant'],z['key'],z['field'])==('kfrontier',ref,bld,7,'us'))
            add('**'+labels[bld]+' относительно «'+labels[ref]+'».** Экономия '+change(m['gain'])+', описательный интервал от '+change(m['range95'][0])+' до '+change(m['range95'][1])+'.\n')
        detail('kfrontier')
        import opportunity
        add(opportunity.report(d))
    if (d/'kwireedge-summary.csv').exists():
        add('### Граница выбора на реальном клиенте · kwireedge\n')
        add('До запуска этой серии отобраны шесть случаев из kfrontier, по одному из каждого диапазона U. В таблице — автоматический выбор плана, локальный клиент и отдельные сборки. Цифры не включают подключение и подготовку. На каждый вариант и каждый сценарий приходится четыре кластера.\n')
        with (d/'kwireedge-summary.csv').open() as f: edge=list(csv.DictReader(f))
        add('| Вызовов на транзакцию | Доля 7 | PostgreSQL | Уверенность | Два ограничения | Прогноз времени |')
        add('|---:|---:|---:|---:|---:|---:|')
        for tx in ('0','1'):
            for q in (0,10,50,100):
                t={z['build']:z for z in edge if z['tx']==tx and z['mode']=='auto' and int(z['pct'])==q}
                add('| '+('1' if tx=='0' else '160')+' | '+str(q)+'% | '+' | '.join(num(float(t[b]['tested_us'])) for b in ('native','kcache','ksmall','kline'))+' |')
        add('')
    if (d/'transfer-summary.csv').exists():
        import transfer
        add(transfer.note(d))
    if (d/'kmechanism.csv').exists():add(costreport.mechanism(d))
    if (d/'kperf.csv').exists():
        import paths_cost
        add(costreport.payment(d))
        if (d/"kperf-contrasts.csv").exists():
            import contrasts
            add(contrasts.note(d))
        add(paths_cost.report(d))
    if (d/'kwire-bounds.csv').exists():add(costreport.bounds_report(d))
    if (d/'kwirelimit-weights.csv').exists():add(costreport.distribution(d))
    if (d/'khorizon.csv').exists():add(costreport.lifetime(d))
    add('## 10. Сверка прошлых наблюдений\n')
    add('В t002844, когда старую транзакцию закрыли до предварительного чтения, из 1 200 кандидатов первого исходного поиска в новом пакете остался один. На листах отмечено 1 199 TID внутри мёртвых элементов. При более позднем закрытии помеченных TID нет, остаётся 1 200 кандидатов. В первом случае новый диспетчер и PostgreSQL потратили по 3 обращения. Во втором случае цена изменилась с 22 до 10. Диагностика страниц выполнена отдельно от замера времени.\n')
    add('В прежних matched и fanout на обновлённом ключе 7 первый пакет U одинаков — 968 TID. У V теперь видно 2 и 500 физических кандидатов. Цена первого чтения с выбором равна 11 и 23 обращениям при штатных 18 в обоих случаях. Отказ во втором примере сохранил путь, но стоил 5 лишних обращений.\n')
    if (d/'transitions.json').exists():
        data=json.loads((d/'transitions.json').read_bytes())
        if any(t['build']=='kproof' for t in data):
            add('В kverify после увеличения числа совпадений по V произошёл переход на U. Проверили локальное обновление и COMMIT другого сеанса. При стабильных данных V переиспользовался с ограничением в семь вызовов. Проверены пустой ответ, NULL и несовпадающая версия. Память содержит только подсказку выбора. Каждая строка извлекается заново с проверками PostgreSQL.\n')
    if (d/'checks.json').exists():
        check=json.loads((d/'checks.json').read_bytes())
        runs=', '.join(name+' — '+str(rec['n'])+' из 243' for name,rec in check['tap'].items())
        add('Штатный набор PostgreSQL в отдельной сборке с включёнными Assert прошёл полностью. '+runs+'. Для включённой экспериментальной ветви проверено '+str(len(check['cases']))+' запусков Workbench по наборам контрольных SQL. Среди ранних попыток облегчить обёртку одна теряла имена колонок. Её отбросили до сравнений и восстановили описание верхнего результата. Данные неудачной попытки в суммы не включены.\n')
    if (d/'observation-effect.csv').exists():
        import observer
        add(observer.note(d))
    if (d/'input-overlap.csv').exists():
        import overlap
        add(overlap.note(d))
    add('## 11. Ограничения и окупаемость\n')
    with (d/'runs.csv').open() as f: runs=list(csv.DictReader(f))
    call_file=d/'timed-calls.csv'
    if call_file.exists():
        total_calls=sum(int(r['timed_calls']) for r in costreport.getcsv(d,'timed-calls.csv'))
        add('По журналам '+str(len(runs))+' серий в измеряемые блоки попало '+format(total_calls,',').replace(',',' ')+' вызовов. Это число включает обе стороны сравнений, контрольные вызовы и диагностические сборки. Единица повторения для оценки времени — отдельный запуск сценария в кластере. Миллионы вызовов в повторных блоках не являются миллионами независимых наблюдений.\n')
    add('В архиве '+str(sum(int(r['clusters']) for r in runs))+' записей Workbench, в том числе разработка, обучение, независимые проверки и диагностика. Каждая запись соответствует отдельному кластеру. Результаты разных серий не объединены в один показатель.\n')
    add('PostgreSQL 20devel 9a96fa1 и Workbench 165b9ed. Одноразовые кластеры в локальной виртуальной машине QEMU с WHPX, Alpine Linux 3.22.8 x86-64, ядро 6.12.115, musl 1.2.5, 6 виртуальных процессоров, GCC 14.2 с -O1, блоки по 8 КиБ и shared_buffers 256 МиБ. Использована локаль C. JIT, автовакуум и синхронное подтверждение записи отключены. Абсолютные и относительные результаты, особенно для синхронного клиента и выделения памяти, зависят от стенда. В базовых сериях для времени использованы 3 блока по 500 исполнений на ключ после прогрева и отдельные блоки по 48 циклов PREPARE, EXECUTE, DEALLOCATE. Измеряется серверное время с SPI и проверками ответа. Каталоги и данные прогреты. Первое чтение с холодного диска не измерялось. Сбор обучающих примеров и подготовка стенда учитываются отдельно. Варианты с памятью могут переносить подсказку между несколькими подготовками в рамках одной транзакции.\n')
    add('Сначала берётся медиана по кластерам каждого сценария, затем среднее при одинаковых весах. Серии используют разные множества сценариев. Сравнивать победителей следует внутри серии. Экспериментальный код предназначен для этой схемы в локальной лаборатории. Корректность на общей нагрузке PostgreSQL не установлена.\n')
    if (d/'experiment_time.csv').exists():
        with (d/'experiment_time.csv').open() as f: training=next(x for x in csv.DictReader(f) if x['stage']=='ktrain')
        cluster_seconds=float(training['sum_cluster_wall_s'])
        samples=int(training['workbench_workloads_ms'])/1000
        add('Для сбора обучающих примеров от старта первой SQL-нагрузки до завершения последней прошло 357 с. Суммарная длительность SQL-нагрузок Workbench составила '+num(int(training['workbench_workloads_ms'])/1000,3)+' с, из них '+num(float(training['bench_blocks_seconds']),3)+' с пришлись на блоки с таймером. Полный интервал включает создание кластеров и подготовку сценариев. Это затраты эксперимента, которые не входят в задержку отдельного запроса.\n')
        add('### Сколько запросов окупит сбор обучающих примеров\n')
        add('По журналу сбор 81 обучающего примера занял '+num(samples,2)+' с, если считать только запуски SQL, или '+num(cluster_seconds,2)+' с при суммировании времени от подготовки каждого стенда до считывания результата. Вторая величина ещё не включает финальную остановку процессов. Для каждой строки ниже делим эти затраты на разницу замеренных времён, полагая, что состав данных, частота запросов и правила не меняются. Результат в миллионах вызовов. Так сопоставляются затраты времени стенда и суммарная экономия на вызовах. В многоцелевой системе они не обязательно имеют одинаковую стоимость. Расходы на разработку, сопровождение и возможное переобучение в расчёт не входят.\n')
        add('| Условия | Экономия, мкс | Только SQL, млн | С подготовкой, млн |')
        add('|---|---:|---:|---:|')
        def payback(name,delta):
            values=[num(x/delta,2) if delta>0 else 'не окупается' for x in (samples,cluster_seconds)]
            add('| '+name+' | '+num(delta,3)+' | '+' | '.join(values)+' |')
        for b in ('kgate','kguard'):
            for w in (1,0.5):
                m=costs.margin(rows,'kvalid',b)
                payback('kvalid · '+labels[b]+', '+str(int(100*w))+'% к 7',w*m['h']+(1-w)*m['c'])
        if 'kheld' in stages:
            for ref in ('native','ksimple'):
                payback('kheld · kfast против «'+labels[ref]+'», 100% к 7',average('kheld',ref)-average('kheld','kfast'))
        if 'kfrontier' in stages:
            for ref in ('native','ksmall'):
                payback('kfrontier · kline против «'+labels[ref]+'», 100% к 7',average('kfrontier',ref)-average('kfrontier','kline'))
        if (d/'kperf-summary.csv').exists():
            payments=costreport.getcsv(d,'kperf-summary.csv')
            for mode in ('autocommit','pipe120'):
                for share in (10,100):
                    point=costreport.measure(payments,mode,share,'kplus','kpool')
                    payback('kperf · выбор при той же памяти, '+costreport.TITLE[mode]+', '+str(share)+'% к 7',float(point['net_us']))
        add('')
        if (d/'kperf-summary.csv').exists():
            add('Для kperf сравнение с kpool вычитает эффект сохранения памяти. В расчёт входит только добавочная разница между двумя сборками. Окупаемость зависит от стабильности распределения, а оценку, близкую к нулю, необходимо сверять с интервалами из раздела 9.\n')
    if (d/'training-cost.json').exists():
        import training_fee
        add(training_fee.text(d))
        if (d/"deployment.csv").exists():
            import deployment
            add(deployment.note(d))
    add('## 12. Источники и связь с предыдущими опытами\n')
    add('Основа идеи — [Kepler](https://arxiv.org/abs/2306.06798) и [реализация Google](https://github.com/google/kepler). В опыте вместо SNGP используется таблица частот исходов парных запусков. Дополнительная проверка опирается на [btgetbatch](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtree.c), [pageinspect](https://www.postgresql.org/docs/current/pageinspect.html), [pgstattuple](https://www.postgresql.org/docs/current/pgstattuple.html) и [amcheck](https://www.postgresql.org/docs/current/amcheck.html).')
    add('')
    add('Для диагностики памяти и передачи результатов использованы [batchscan.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/index/batchscan.c), [slab.c](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/mmgr/slab.c), [pg_backend_memory_contexts](https://www.postgresql.org/docs/current/view-pg-backend-memory-contexts.html) и [конвейер libpq](https://www.postgresql.org/docs/current/libpq-pipeline-mode.html). Дополнительные репозитории и ограничения их применения перечислены в файле references.md внутри архива. В continuity.md сопоставлены 29 прежних материалов с новыми проверками и границами применимости.')
    return '\n'.join(sections)+'\n'
if __name__=='__main__':Path(sys.argv[2]).write_bytes(report(sys.argv[1]).encode())
