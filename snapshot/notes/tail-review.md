# Хвост MCV и память generic-плана

PostgreSQL 20devel `9a96fa1fb5bb`, статическая проверка [profile и frequency](reuse_plugin.py). Сервер не запускался.

**Сумма и длина всего списка исправляют оценку редкого R. Для отброшенных частых ключей та же формула может ошибаться на три порядка.** В [var_eq_const](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/adt/selfuncs.c#L447-L511) PostgreSQL переходит к остаточной массе только после проверки всех ключей.

Пусть D — оценка числа различных ненулевых значений, M — длина MCV, K = min(32,M), S(j) — сумма первых j частот в double. Для неуникального столбца и ненулевого аргумента, заведомо отсутствующего **во всём** MCV, оценка PostgreSQL равна `clamp(1 − null_frac − S(M), 0, 1) / max(1, D − M)` с верхней отсечкой по последней частоте при M > 0. Округлять число строк в конце. При пропуске первых K старый вариант усредняет сразу две группы — отброшенные частые ключи и остальную массу. По одному факту пропуска отличить их нельзя.

## Контрпример прямо из наблюдаемого проигрыша

В [freshreuse01 a_rich](reuse_fresh.py) у id 92 173 строки и D = 51. При полном образце [в кандидаты попадают повторы](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/commands/analyze.c#L2724-L2752), [отсечение по значимости отключено](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/commands/analyze.c#L3168-L3174). По генератору ожидаются 50 MCV с численностями 10 807, 8 154, 4 319, затем 37 × 1 466 и 10 × 1 465. Остаётся один id из запроса R.

| Аргумент | Факт | Остаток после 32 | Остаток после 50 при хранении 32 |
|---|---:|---:|---:|
| R, код 101 | 1 | 1 388 | 1 |
| Ранг 33, код 20029 | 1 466 | 1 388 | 1 |
| Последний MCV | 1 465 | 1 388 | 1 |

Первые 32 покрывают 65 794 строки. Остаток 26 379 / 19 = 1 388,37. Все 50 покрывают 92 172 строки. С [частотами float4](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/commands/analyze.c#L2888-L2905) остаток равен примерно 1,003 строки. Для ранга 33 проверить `id = 3100861266` и фактическую позицию в pg_stats. Это прогноз по данным генератора. Для проверки маршрута сохранить ширину a, менять только id, фиксировать оценку, выбранного ребёнка и P+E.

**Дешёвая страховка для bigint** — оставить минимум и максимум выброшенных ключей. За границей этого отрезка использовать полную остаточную массу. Внутри сохранять прежнюю оценку или проверять точное членство. Для данного примера все отброшенные коды ≥ 20029. При широком диапазоне лучше отсортировать сохранённые пары по ключу. Для 1000 ключей двоичный поиск требует до 10 сравнений вместо 1000. При M > 1000 проблема повторяется.

## Измерение в том же backend

В [observe](reuse_probe.py) после проверки имени и привязки SQL к источнику можно добавить следующий код. Нужен заголовок `utils/memutils.h`.

```c
if (src->gplan)
{
    MemoryContextCounters m;
    MemoryContextMemConsumed(src->gplan->context, &m);
    ExplainPropertyUInteger("PlanTotal", NULL, m.totalspace, es);
    ExplainPropertyUInteger("PlanUsed", NULL, m.totalspace - m.freespace, es);
}
```

[Счётчики включают потомков](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/mmgr/mcxt.c#L810-L856). Это резерв и занятое место [включая заголовки и округление AllocSet](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/mmgr/aset.c#L1643-L1673). Для дешёвого измерения одного резерва достаточно `MemoryContextMemAllocated(ctx,true)`. [При сохранении](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/cache/plancache.c#L1337-L1359) generic переподчиняется CacheMemoryContext. Поэтому EXPLAIN MEMORY и src->context не измеряют его размер. Даже при Origin=C может храниться отвергнутый generic. Фиксировать VersionG.

Для отдельного контроля с отключённым lab.path взять один снимок [pg_backend_memory_contexts](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/adt/mcxtfuncs.c#L88-L145). В нём идентификаторы path временные, ident может обрезаться. Суммировать поддеревья отдельно.

```sql
WITH m AS MATERIALIZED (SELECT * FROM pg_backend_memory_contexts)
SELECT p.path, p.ident, sum(c.total_bytes), sum(c.used_bytes)
FROM m p JOIN m c ON c.path[1 : p.level] = p.path
WHERE p.name = 'CachedPlan'
GROUP BY p.path, p.ident;
```

## Границы затрат

* 1000 ключей допустимы в копируемом custom_private. Копировать текст до free_attstatsslot, хранить значения bigint по значению. [Кэш копирует дерево](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/cache/plancache.c#L1108-L1126), [последняя ссылка освобождает контекст](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/cache/plancache.c#L1437-L1455). Проверять плато при повторных EXECUTE и исчезновение контекста после DEALLOCATE без активного портала. RSS может оставаться высоким из-за [повторного использования блоков](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/mmgr/aset.c#L674-L711).
* При построении [декодируется весь массив](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/cache/lsyscache.c#L3575-L3616) даже при K = 32. В этих опытах target = 350 ограничивает фактическую длину. Для 1000 нужны отдельные данные и target ≥ 1000. [Порог ANALYZE 1024](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/commands/analyze.c#L2012-L2021) относится к сырому размеру varlena. При 1000 предельно широких text одни значения занимают около 1 МиБ на план и backend.
* Значения [PARAM_EXTERN](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/nodes/params.h#L55-L74) читать в BeginCustomScan этого запуска. Для лабораторного прямого массива исключить paramFetch и paramCompile. [texteq](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/adt/varlena.c#L1432-L1478) при равной длине и детерминированной колляции сравнивает байты. Длинный общий префикс даёт до O(K × ширина) работы. Подготовить аргумент один раз. Проверять колляцию и оператор статистики.
* В auto [решение принимает цена корня](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/cache/plancache.c#L1321-L1392). Плата за профиль, копирование и сравнения автоматически туда не попадает. [История сохраняется при перепланировании](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/cache/plancache.c#L936-L945). [Прямой подписки на STATRELATTINH нет](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/cache/plancache.c#L154-L167), [pg_class может остаться без обновления](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/commands/vacuum.c#L1631-L1635). После ANALYZE сверять VersionG и оценки, для независимого опыта заново подготовить запрос.
