# PG 20devel · 9a96fa1f · проба до 17 TID в BeginCustomScan

**Вызывать `tableam_index_getnext_tid()` для B-tree нельзя.** [Хелпер](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/access/tableam_indexscan.h#L37-L64) без проверки вызывает `amgettuple`. В [bthandler](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtree.c#L169-L176) там NULL, реализован `amgetbatch`. Обычный heap AM выбирает [другую ветку](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/heap/heapam_indexscan.c#L507-L526).

## Лабораторный путь

Только последовательная локальная проба на обычной heap-таблице, валидных простых полных B-tree из плана, без RLS, без `EXEC_FLAG_EXPLAIN_ONLY`, с уже известными non-NULL значениями и обычным MVCC-снимком. Heap Relation нужен из RTE. Держать блокировки обеих relations, для SELECT индекс открывать как [ExecInitIndexScan](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/executor/nodeIndexscan.c#L976-L991). В [ScanKeyEntryInitialize](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/executor/nodeIndexscan.c#L1304-L1314) ставить номер атрибута **индекса**, стратегию равенства, тип RHS, совпадающую колляцию и функцию равенства opfamily. На штатных классах это 1 для `t_a(a)`, TEXTOID/F_TEXTEQ, и 2 для `t_by_id(tenant_id,id)`, INT8OID/F_INT8EQ. Для каждой пробы отдельный дескриптор.

```c
IndexScanDesc s = index_beginscan(heap, idx, false, estate->es_snapshot,
                                  NULL, 1, 0, SO_NONE);
BatchRingItemPos *p = &s->batchringbuf.scanPos;
int n = 0;

index_rescan(s, &key, 1, NULL, 0);
Assert(s->usebatchring && s->batchImmediateUnguard && !s->parallel_scan);
while (n < 17)
{
    IndexScanBatch b;
    CHECK_FOR_INTERRUPTS();
    if (!tableam_index_scanpos_advance(s, ForwardScanDirection, &b, p))
    {
        b = tableam_index_fetch_next_batch(s, ForwardScanDirection, b, p);
        if (!b)
            break;
        tableam_index_scanpos_nextbatch(s, ForwardScanDirection, b);
    }
    n++;
}
index_endscan(s);
```

[Внутренний протокол](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/heap/heapam_indexscan.c#L888-L970) из `access/tableam_indexscan.h` зависит от ревизии. Копировать TID в `xs_heaptid` для счётчика необязательно. Первый advance сам задаёт `b=NULL`. [Режим plain MVCC](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/index/indexam.c#L345-L400) [снимает pin и lock листа](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/index/batchscan.c#L107-L143) сразу. Без получения слотов проба не читает страницы целевой heap/VM. [index_endscan](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/index/indexam.c#L444-L483) обязателен и на отсечке, [остаток кольца убирается штатно](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/table/tableam_indexscan.c#L75-L97). Закрыть самостоятельно открытый индекс. Не использовать позицию для запуска дочернего плана.

## Что ограничено

- `17` означает ≥17 индексных TID. Отсутствует проверка видимости и HOT. [LP_DEAD обычно пропускается](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/index/genam.c#L110-L122), новых пометок без heap-проверки нет. Даже одинаковый снимок не фиксирует физическое состояние. Использовать только для выбора эквивалентного пути.
- Успешных партий ≤17. До последней выдано ≤16 записей, последняя [разворачивает posting lists листа целиком для совпадений](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L243-L307). Итого материализовано ≤16 + [MaxTIDsPerBTreePage](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/access/nbtree.h#L175-L188), то есть ≤1374 при 8 КиБ. Две отдельные пробы могут выдать суммарно 34 TID.
- Лимита страниц, поисков и времени нет. [Пустые листы](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtsearch.c#L1767-L1854) обходятся внутри вызова. Для [пропущенного tenant_id](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtpreprocesskeys.c#L130-L137) [btgetbatch](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtree.c#L249-L261) повторяет поиски вплоть до обхода всего индекса при отсутствующем id. Ради предсказуемого бюджета лучше исключить эту вторую пробу.
- [idx_scan](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtsearch.c#L941-L947) растёт по числу поисков, [idx_tup_read](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/access/tableam_indexscan.h#L511-L555) по продвинутым позициям. NULL instrumentation не отменяет pgstat. При SERIALIZABLE возможны [предикатные блокировки](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtreadpage.c#L196) даже без выдачи строк. Проба прогревает буферы и добавляет время инициализации, которое следует измерять отдельно от повторного поиска в дочернем узле.
