# Проверка btphasejump · 9a96fa1f

Для штатных integer_ops и корректного B-tree в [патче](../btphasejump.patch) не нашёл способа потерять совпадение. Доказательство относится к локальному отрезку одного листа. Оно не зависит от равных размеров групп, плотности tenant, знания r или предсказания F.

## Почему можно пропустить отрезок

1. [`_bt_set_startikey`](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L856-L935) уже исключил из проверки первый атрибут. На некрайнем листе после первой страницы поиска, при `startikey=1`, `forcenonrequired=true` и двух ключах остался ровно один скалярный int8eq. [На несовпадении](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L1489-L1518) continuescan остаётся true. [Возврат](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L1196-L1212) происходит до изменения массива, lookahead или позиции перехода. На совпадении прямое сравнение даёт тот же bool, сохранение TID общее. [Высокий ключ](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L323-L337) проверяется штатно после сброса.
2. У концов одинаковый tenant, отличный от NULL. [int4cmp](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtcompare.c#L193-L199) группирует такие ключи непрерывно. Внутри интервала [int8cmp](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtcompare.c#L256-L262) упорядочивает id монотонно при любом сочетании ASC/DESC. NULL у края группы не может лежать между двумя не-NULL id этой группы. Два строгих сравнения одного знака исключают попадание внутри, включая повторы и posting lists. Сравнение без вычитания корректно и на границах bigint. Равный или неподходящий дальний конец не принимается. При отказе очередного удвоения `safe` остаётся последним доказанным концом.
3. [При чтении страницы](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtsearch.c#L1788-L1819) сохраняется блокировка, указатели не переживают [разблокировку](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtsearch.c#L1867-L1871). Дальний конец может иметь LP_DEAD. В nbtree [ItemIdMarkDead](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtree.c#L514-L532) [сохраняет содержимое](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/storage/itemid.h#L158-L182), ключ остаётся пригодным для ограничения. Аналогично [штатный lookahead](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L2080-L2100) читает позицию без фильтра LP_DEAD. Малое расхождение состояния возможно при мёртвом последнем конце — штатный проход мог оставить `pstate.offnum` раньше safe. В этой ветке нет трёх перепроверок для lookahead, а поле больше нигде не управляет переходом. Для буквального совпадения состояния можно не принимать конец при `ignore_killed_tuples && ItemIdIsDead(endid)`.

## Стоимость и ограничения

На M физических позициях цикла попыток не более ⌊M/32⌋, дополнительных обращений к дальнему концу не более 2⌊M/32⌋. Неудачная первая проба блокирует следующие 31 позицию. После k ≥ 1 успехов и отказа проверено k+1 концов и покрыто 32·2^(k−1) позиций. При последнем укороченном успехе k ≥ 2 база покрытия уже не меньше 32·2^(k−2). Во всех случаях интервалы для этой оценки не пересекаются. Это O(M), новых буферов и памяти под списки нет. Длинный непрерывный промах до края требует логарифмического числа проб. Для коротких групп ожидаются добавочные проверки без экономии. `offnum+31` и удвоение span укладываются в int даже на 32 КиБ, [число позиций ограничено размером листа](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/access/itup.h#L167-L186).

Корректность специализации зависит от [штатных процедур семейства](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/catalog/pg_amproc.dat#L149-L171). Нельзя распространять её на другой порядок сравнений по одним типам. Одиночный [ANY после упрощения](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtpreprocesskeys.c#L2316-L2339) может попасть в ветку. Bitmap Index Scan и Index Only тоже могут её использовать. Первые страницы поисков, правый край, обратный и параллельный проход патч не ускоряет. Сравнение с btleafline смешивает два изменения — исчезновение повторного вызова int8eq при совпадении и прыжки. Для абляции нужен тот же код с отключённым блоком `if (!passes_quals && ...)`.

## Контроль

В памяти проверил 78 336 сочетаний на модели отсортированного листа, 24 длины от 1 до 1051, 6 раскладок, 16 комбинаций порядка и NULL, 17 целей, 2 режима LP_DEAD. Во всех случаях совпала упорядоченная выдача с кратностями и соблюдены обе границы. Из 266 426 попыток 83 423 пропустили позиции. Это проверка алгоритма на модели. C и сервер не запускались.

Для реального теста поместить целевые строки на **промежуточный лист после успешного перехода по ссылке** и считать входы в ветку. На смещениях 30…33, 62…65 и 126…129 от старта пробы поставить по очереди единственное попадание, дубликаты с dedup on/off, смену tenant с возвратом id и переход к NULL. Отдельно проверить равный дальний конец, попадание между концами разного знака, отсутствие цели, LP_DEAD на конце, HOT и повторное использование курсора после смены направления. Сравнить выдачу всех TID и порядок с базой, S и V, переходы через high key и число реально пропущенных позиций. Одинаковое число результирующих строк само по себе пропуск не исключает.

Совмещая со [счётчиками](../btmeter.patch), нельзя сравнивать исходный F и F после изменения напрямую. Поле 17 находится внутри `_bt_check_compare`. Обычные bigint теперь обходят эту функцию даже без успешного прыжка. Для сравнения отдельно нужны число позиций на подходящих листах, число прямых проверок, дальних проб и принятых интервалов. Не считать `safe − offnum` числом сэкономленных сравнений — в него входят дальние концы и потенциальные LP_DEAD.

<details>
<summary>Воспроизведение проверки модели в Python 3</summary>

Виртуальный лист задаётся упорядоченным списком (tenant, id, LP_DEAD, кратность). Модель проверяет правило пропуска и порядок выдачи. Она не рассчитывает, как записи упакованы в BLCKSZ, и не моделирует конкурентную очистку. Порядок счётчиков в конце — тесты, попытки, обращения к дальнему концу, успешные переходы, позиции после старта до safe включительно. Последнее число включает проверенные дальние концы.

```python
from itertools import product
from random import Random

rng = Random(23591)
lo, hi = -(2**63), 2**63 - 1
lengths = (1, 2, 30, 31, 32, 33, 62, 63, 64, 65, 66, 95, 96, 97,
           126, 127, 128, 129, 255, 256, 257, 261, 512, 1051)
targets = (lo, -1, 0, 1, 30, 31, 32, 33, 61, 62, 63, 64, 65, 126, 127, 128, hi)

def check(page, target, ignore_dead):
    n = len(page)
    out = []
    pos = gate = attempts = probes = jumps = skipped = 0
    while pos < n:
        x, v, dead, count = page[pos]
        if ignore_dead and dead:
            pos += 1
            continue
        if (x is not None and v is not None and count == 1
                and target != v and pos >= gate and pos + 31 < n):
            attempts += 1
            safe, span, gate = pos, 32, pos + 32
            while True:
                end = min(n - 1, pos + span - 1)
                y, w, _, size = page[end]
                probes += 1
                if y is None or w is None or size > 1 or y != x:
                    break
                if w == target or (w < target) != (v < target):
                    break
                safe = end
                if end == n - 1:
                    break
                span *= 2
            if safe > pos:
                assert all(row[1] != target for row in page[pos:safe + 1])
                jumps += 1
                skipped += safe - pos
                pos = safe + 1
                continue
        if v == target:
            out.extend((pos, j) for j in range(count))
        pos += 1
    assert out == [(i, j) for i, (_, v, dead, c) in enumerate(page)
                   if v == target and not (ignore_dead and dead)
                   for j in range(c)]
    assert attempts <= n // 32 and probes <= 2 * (n // 32)
    return 1, attempts, probes, jumps, skipped

def order(v, desc, nulls_first):
    if v is None:
        return (0, 0) if nulls_first else (2, 0)
    return (1, -v if desc else v)

def value(i, layout):
    if layout == 0:
        return 1, i
    if layout in (1, 2, 4):
        return divmod(i, {1:31, 2:33, 4:127}[layout])
    if layout == 3:
        return rng.choice([None, 1, 1]), rng.choice([None, lo, hi, 0, 1, -1, 50])
    return i // 64, rng.randrange(-64, 128)

totals = [0] * 5
for n, layout in product(lengths, range(6)):
    for dx, dy, nx, ny in product((False, True), repeat=4):
        page = [(*value(i, layout), layout >= 2 and rng.randrange(8) == 0,
                 2 if layout >= 2 and rng.randrange(12) == 0 else 1)
                for i in range(n)]
        page.sort(key=lambda t: (order(t[0], dx, nx), order(t[1], dy, ny)))
        for k, ignore in product(targets, (True, False)):
            result = check(page, k, ignore)
            totals = [x + y for x, y in zip(totals, result)]
print(totals)
```

</details>
