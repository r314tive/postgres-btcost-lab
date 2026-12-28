# Переход через high key в skip scan · 9a96fa1f

Для [равных групп](jointleaf_rank.py) достаточно моделировать поиск и переходы по листьям. По фактическому параметру из Index Cond удалось восстановить S, V, F и B во всех **472 позициях четырёх серий, 2 152 повтора без прогрева**. Это ретроспективная проверка на сохранённых данных. PostgreSQL не запускался. В period у трёх позиций один и тот же id использован повторно.

## Сначала проверить r

В исходных [period](jointleaf_period.py) при δ = 87, K = 3, 4, 5 на месте r = 1 получились соответственно r = 130, 259, 260. В [подстановке](jointleaf_plan.py) последовательный replace превращает второй шаблон в шаблон с номером K+1, очередная итерация подменяет его снова. Для K = 4 и 5 этим объясняются две из восьми ошибок прежней формулы. При K = 3 меняется число поисков, F остаётся нулём. Контроль для новых записей — формировать параметр сразу из ранга и сверять `id = 3100000019 + 43 × (1 + Kr)` с Index Cond. Число различных пар таблица–ранг в этих 472 позициях равно 469.

## Геометрия и состояние nbtree

Локальные номера групп g = 0…K−1 и строк u = 0…G−1 начинаются с нуля. Ключу соответствует позиция x = gG+u, знак сравнения id с заданным равен знаку `(u−r)K+g`. Только (0,r) даёт равенство. Для листа p правая граница e = (p+1)L. Восстановленный после REINDEX high key H имеет координаты (a,b) = divmod(e,G). Если b = 0, [отсечён суффикс id](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtsort.c#L879-L928). Иначе H содержит оба атрибута первой записи справа. Это свойство данной загрузки с уникальными парами.

1. **Спуск.** Начало с MINVAL по левому краю. При новом поиске текущего tenant t > 0 первая возможная запись имеет позицию x = tG+r. Если x на границе листьев и r > 0, её id **больше** запрошенного. [Поиск в корне](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtsearch.c#L375-L439) попадает слева, на листе допустима позиция сразу после последней записи. При r = 0 совпадающий префикс с [усечённым суффиксом](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtsearch.c#L774-L828) направляет вправо. Если сам t = 0 при повторном поиске в длинной первой группе и x равно границе, совпадают оба атрибута. Тогда поиск тоже идёт вправо из-за усечённого heap TID разделителя.
2. **Обычный лист.** При проверке обязательного ключа [позиции до цели](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L1197-L1259) не продвигают массив. Их можно пропустить арифметически, если не моделируется число проверок и lookahead. При переходе через цель [массив принимает фактический g](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L2370-L2415) и [продвигается ещё на один](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L2442-L2509), если id выше цели. Каждое такое изменение в рамках одного вызова даёт один advances. Если после обновления не было совпадения и H до цели, возникает запрос нового спуска. Если H равен текущему t по первому атрибуту и усечён, взводится scanBehind. В остальных случаях можно продолжать внутри листа.
3. **Сама граница.** Если [при продвижении на H](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L2631-L2685) обязательные ключи остались неудовлетворёнными, запрашивается новый спуск. Если H усечён и при продвижении пришлось опереться на отсутствующий id, выбирается сосед с scanBehind. Если совпал весь ключ либо до продвижения дело не дошло, переход обычный. Запрос нового спуска ещё не означает, что он произойдёт. При [!firstpage или advances > 3](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L2766-L2829) выбирается сосед с scanBehind, иначе needPrimScan и новый поиск.
4. **Сосед.** При scanBehind проверяется уже [high key соседа](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L198-L230). Если он раньше цели или сравнение дошло до [отсутствующего суффикса](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L1887-L1901) при совпавшем tenant, [проверка отказывает](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L949-L982). Страница уже прочитана, F не растёт, немедленно нужен новый поиск. На остальных промежуточных соседях [пропускается tenant](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L857-L934), проверяются L записей. [Перед H](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L323-L337) массив сбрасывается в MINVAL. На крайнем правом листе H отсутствует, этот режим отключён.

## Исполняемый псевдокод

`seek` начинает поиск, `next` продолжает без условия, `behind` требует перепроверки. S — поиски, V — входы в _bt_readpage, A — отказы на соседях, R — единица, если на крайний лист пришли по ссылке. При N mod L = 1 последняя страница содержит L+1 записей. В [bulk build](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtsort.c#L849-L891) переполнение мягкого порога проверяется при поступлении следующей записи. Это существенно в rank при K=64, G=208, L=261.

```python
def phase(K, G, L, r):
    assert 1 <= K < 2**31 and G > 0 and 0 <= r < G and L >= 2
    N = K * G
    last = max(0, (N - 2) // L)
    t, mode = -1, "seek"
    S = V = F = A = 0
    while True:
        first = mode == "seek"
        if first:
            S += 1
            x = 0 if t < 0 else min(N, t * G + r)
            p = 0 if t < 0 else min(last, (x - int(t > 0 and r > 0)) // L)
        else:
            p += 1
            x = p * L
        V += 1
        if p == last:
            R = int(not first)
            assert F == L * (V - S - A - R)
            return S, V, F, A, R

        e = (p + 1) * L
        a, b = divmod(e, G)
        if mode == "behind" and (a < t or (a == t and (b == 0 or b < r))):
            A += 1
            mode = "seek"
            continue

        advances = 0
        if not first:
            F += L
            x, t = e, -1

        while True:
            if t >= 0:
                x = max(x, min(e, t * G + r + int(t == 0)))
            g, u = divmod(x, G)
            cut = x == e and u == 0
            cmp = (u - r) * K + g
            if x == e and (g < t or (g == t and (cut or cmp <= 0))):
                mode = "next"
                break

            advances += 1
            t = g + int(not cut and cmp > 0)
            retry = "behind" if not first or advances > 3 else "seek"
            if x == e:
                mode = "behind" if cut else "next" if cmp == 0 else retry
                break
            if cmp != 0:
                if a < t or (a == t and 0 < b < r):
                    mode = retry
                    break
                if a == t and b == 0:
                    mode = "behind"
                    break
            x += 1
```

## Замкнутая формула F для L < G ≤ 2L

Положим d = G−L, p = L/gcd(L,d), h = G/gcd(L,d). Через p групп проходят ровно h страниц. Индекс крайнего листа J = ⌊(KG−2)/L⌋, число внутренних по положению листьев T = max(0,J−1). Тогда по приведённым переходам получается следующий кандидат для числа линейных листьев F/L.

- При d < r < L положить w = 1+⌊(L−r)/d⌋. Суммировать `min(w, max(0, J−jh))` по j = 1, 2, … до jh ≥ J.
- При r = L положить c = min(T, 1+⌊L/d⌋). Результат `c + ⌊T/h⌋ − ⌊c/h⌋` для d < L и просто c при d = L.
- В остальных случаях результат равен нулю.

**Условие начала.** В группах g > 0 первая запись на позиции gG+r строго больше цели. После неё требуется t = g+1. До ближайшего H остаётся не более L позиций. Так как G > L, этот H раньше следующей цели. Исключение — усечённый H, когда он приходится на общий край jhL = jpG. У предыдущей группы позиция поиска равна `(jh−1)L + (r−d)`. Она попадает в последний лист перед краем при r > d. При r = d > 0 поиск останавливается левее, поскольку id в полном разделителе уже больше цели. Переход на соседа при усечении даёт проверки F только если его H с b = L не откажет, то есть r ≤ L.

**Длина.** Сразу после общего края остатки b на следующих H равны L, L−d, L−2d, … до переноса. При d < r ≤ L сосед проходит при b ≥ r. Первый меньший b завершает участок. Получается w листьев, ограниченных правым краем. Поэтому при r = L каждый такой участок даёт ровно один лист.

**Особая первая группа.** При r = L совпадение H на первом листе пропускает обычный спуск и открывает участок с листа 1. Пока b убывает ниже L, продвижение после сброса MINVAL оставляет текущий tenant. H следующего листа либо указывает больший tenant, либо при переносе получает b ≥ L. Это даёт 1+⌊L/d⌋ принятых соседей до первого отказа или конца. Из общей периодической суммы нужно убрать уже принятые страницы jh ≤ c. При d = L ранний участок даёт до двух листьев, а все последующие совпадения границ попадают в случай r = d.

```python
from math import gcd

def closed(K, G, L, r):
    assert L < G <= 2 * L and 0 <= r < G
    d = G - L
    h = G // gcd(L, d)
    J = (K * G - 2) // L
    T = max(0, J - 1)
    if r == L:
        c = min(T, 1 + L // d)
        return L * (c if d == L else c + T // h - c // h)
    if d < r < L:
        w = 1 + (L - r) // d
        q, tail = divmod(J, h)
        return L * ((q - 1) * w + min(w, tail) if q else 0)
    return 0
```

В области формулы совпало 376 из 376 позиций (1 544 повтора). Дополнительно замкнутая форма совпала с автоматом на сетке из 126 720 наборов для L = 2…25, всех G = L+1…2L, всех r, K из {1,2,3,7,9,10,11,20,25,30,31,34,41,53,64}. Это проверка двух выводов из одной логики. Независимый новый запуск ещё нужен. Полезный контроль — d = 87, L = 261, K = 13, r = 261. Предсказано 7 линейных листьев (1…4, 8, 12, 16), F = 1827, S = 7, V = 18, B = 26.

## Откуда остатки прежней формулы

- При δ, делящем L, K = L/δ + 1 и r = L первый H точно совпадает с целью. После общего края усечённый H ведёт на соседа. На его границе b = L, a > 0, значит, id уже выше цели и проверка разрешает проход. Во всех четырёх примерах V = K+2, S = R = 1, A = 0 и F = K·L. Старый предел K−1 недосчитывал один лист.
- При δ = 87, K = 4 или 5, r = 65 спуск из листа 2 пропускает лист 3 с общим краем. На листе 2 H соответствует (2,87), после продвижения нужен t = 3. Новый поиск в позиции 3·348+65 сразу попадает на лист 4. F = 0. Геометрического совпадения границ недостаточно.
- Два оставшихся расхождения относятся к подменённым r = 1 выше. [Исправленная подстановка](phase_path.py) даёт при G = 348 и r = 1 ровно F = 0. Для [K = 3](../evidence/phase_path-path-b8-k3-g348.json.gz), [K = 4](../evidence/phase_path-path-b8-k4-g348.json.gz) и [K = 5](../evidence/phase_path-path-b8-k5-g348.json.gz) получено S = V = 4, 5 и 6 соответственно.

Отдельно проверены все 144 позиции phase_path, по два повтора. По сохранённым [трассам](../btphases.patch) совпали S, V, F, B, а также A по числу страниц с полем 15 равным 2 и R по нулевому полю firstpage последнего посещения (индекс 1). Для 80 позиций в области замкнутой формулы совпал и её прогноз. Часть входов повторяет прежние серии.

## Границы F

В этой конструкции `F = L × (V − S − A − R)`. [Счётчик F](../btmeter.patch) фиксирует входы в _bt_check_compare с forcenonrequired и начальным ikey = 1. В общем случае число проверок может отличаться от числа TID и от числа операторов сравнения. Мешают LP_DEAD, NULL, дубликаты с posting, постоянный второй ключ, частичная заполненность, другой порядок, дополнительные условия, прерывание выдачи и конкурентные изменения. Здесь один внутренний уровень, прогретая метастраница и один heap-доступ, поэтому B = S+V+1.

Замена A+R единицей в прежней формуле ошибается на 8 из 472 позиций. В [rank K=42, G=2102, L=1051](../evidence/jointleaf_rank-rank-b32-k42-rows2102.json.gz) при r = 1576 получается S = 43, V = 84, B = 128. На 41 соседе проверка H отказывает ещё до проверки id на листе. F = 0 при прежнем прогнозе 42 040. При G = 2L и r > L первый лист новой группы заканчивается H с b = L < r. Он и вызывает повторный спуск.

## Сверка из work/next

Выполнить блоки вместе в Python 3. Зависимость от записанного плана ограничена сверкой и восстановлением фактического ранга.

```python
from pathlib import Path
import gzip, json, re

for series in ("period", "phase", "rank", "jump", "phase_path"):
    n = 0
    cases = set()
    traced = series == "phase_path"
    prefix = series if traced else "jointleaf_" + series
    version = "btphases" if traced else "btmeter"
    for path in Path("evidence").glob(f"{prefix}-*.json.gz"):
        with gzip.open(path) as f:
            rec = json.load(f)
        q = rec["params"]
        K, G, L = q["k"], q["per"], q["L"]
        run = next(u for u in rec["parts"] if u["v"] == version)
        for i, (arm, slot, rep, meter) in enumerate(rec["labels"]):
            if arm != "i" or rep < 0 or meter != 1:
                continue
            plan = run["plans"][i - 1]["Plan"]
            ctr = run["plans"][i]["Plan"]
            value = int(re.search(r"'(\d+)'", plan["Index Cond"])[1])
            r, rem = divmod(value - 3100000019 - 43, 43 * K)
            assert rem == 0
            S, V, F, A, R = phase(K, G, L, r)
            if traced:
                ctr, pages = ctr
                assert r == q["ranks"][slot-1]
                assert A == sum(z[15] == 2 for z in pages)
                assert R == 1 - pages[-1][1]
            if L < G <= 2 * L:
                assert closed(K, G, L, r) == F
            assert (S, V, F) == (ctr[0], ctr[5], ctr[17])
            assert S == plan["Index Searches"]
            assert S + V + 1 == plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]
            n += 1
            cases.add((path.name, slot, r))
    print(series, len(cases), n)
```

| Серия | Позиций | Повторов |
|---|---:|---:|
| period | 120 | 360 |
| phase | 144 | 432 |
| rank | 128 | 640 |
| jump | 80 | 720 |
| phase_path (отдельная проверка) | 144 | 288 |
