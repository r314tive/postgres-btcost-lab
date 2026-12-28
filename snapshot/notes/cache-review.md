# Проверка 16 блоков в shared_buffers без их чтения

PostgreSQL 20devel `9a96fa1fb5bb`. **Для опыта в set_rel_pathlist_hook достаточно поиска по BufferTag и одного атомарного чтения состояния при попадании в таблицу отображений.** Это внутренний интерфейс из [storage/buf_internals.h](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/storage/buf_internals.h#L590-L601). Собирать под конкретную ревизию. Разбор статический, модуль здесь не запускался.

## Минимальный фрагмент C

Вызывающий уже проверил тип, права и размер, открыл постоянный или unlogged heap либо физический индекс и держит блокировку отношения. Вход — номер блока main fork, с нуля. Заголовки `postgres.h`, `utils/rel.h`, `storage/buf_internals.h`.

```c
typedef enum { PROBE_UNKNOWN, PROBE_MISS, PROBE_HIT } ProbeResult;

static ProbeResult
probe_one(Relation rel, BlockNumber blk)
{
    BufferTag tag;
    uint32    h;
    LWLock   *lock;
    int       id;
    uint64    state = 0;

    if (RelationUsesLocalBuffers(rel) || !BlockNumberIsValid(blk))
        return PROBE_UNKNOWN;
    InitBufferTag(&tag, &rel->rd_locator, MAIN_FORKNUM, blk);
    h = BufTableHashCode(&tag);
    lock = BufMappingPartitionLock(h);
    if (!LWLockConditionalAcquire(lock, LW_SHARED))
        return PROBE_UNKNOWN;

    id = BufTableLookup(&tag, h);
    if (id >= 0)
        state = pg_atomic_read_u64(&GetBufferDescriptor(id)->state);
    LWLockRelease(lock);

    if (id < 0)
        return PROBE_MISS;
    if ((state & (BM_TAG_VALID | BM_VALID)) == (BM_TAG_VALID | BM_VALID))
        return PROBE_HIT;
    return PROBE_UNKNOWN;
}
```

Сделать до 16 вызовов для **разных** адресов. Две маски `uint16 known, hit` изначально нулевые. Для HIT установить оба бита, для MISS только known. UNKNOWN не прибавлять к промахам. Для анализа отдельно считать занятые разделы и найденные невалидные буферы. Если нужны все 16 ответов ценой ожидания, заменить условное взятие на безусловный вызов [`LWLockAcquire(lock, LW_SHARED)`](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/lmgr/lwlock.c#L1141-L1151) без проверки его результата. У этой функции false означает, что блокировка взята после ожидания. Невалидный буфер всё равно воздержание от прогноза.

## Почему можно без pin

* [InitBufferTag и выбор раздела](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/storage/buf_internals.h#L211-L258) используют физический locator, fork и блок. [BufTableLookup](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/buffer/buf_table.c#L74-L111) требует как минимум разделяемую блокировку соответствующего раздела. Результат −1 означает отсутствие отображения, [индекс дескриптора 0 допустим](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/storage/buf_internals.h#L420-L426).
* Для [смены отображения требуется эксклюзивная блокировка](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/buffer/README#L123-L142), в том числе [при вытеснении](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/buffer/bufmgr.c#L2482-L2541). Поэтому до release известно, какому тегу относится прочитанное состояние. После release остаётся только скалярное наблюдение. Любое использование страницы потребовало бы pin до release и соответствующей защиты содержимого. Не сохранять id или указатель. Атомарное чтение только поля state без LockBufHdr применяется в [pg_buffercache_summary](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/contrib/pg_buffercache/pg_buffercache_pages.c#L589-L616). Чтение изменяемого тега без защиты в этот приём не входит.
* [BM_TAG_VALID означает присвоение, BM_VALID означает готовность данных](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/storage/buf_internals.h#L96-L116). При успешном lookup первый бит ожидается всегда. [Ввод мог ещё не начаться, идти или завершиться ошибкой](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/buffer/bufmgr.c#L2226-L2258). Даже при удержании mapping lock готовность может меняться. [Запись грязной страницы совместима с BM_VALID](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/buffer/bufmgr.c#L7311-L7317), поэтому отбрасывать любой BM_IO_IN_PROGRESS ошибочно.
* [PrefetchSharedBuffer](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/buffer/bufmgr.c#L711-L749) на промахе может запустить ввод. [ReadRecentBuffer](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/buffer/bufmgr.c#L814-L873) требует подсказку о слоте и меняет pin, usage count и статистику. [pg_buffercache_pages](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/contrib/pg_buffercache/pg_buffercache_pages.c#L128-L178) обходит все NBuffers. Фрагмент выше не трогает содержимое целевых страниц и не учитывается как их чтение или попадание в EXPLAIN BUFFERS.

## Контракт вызова и цена

1. В [set_rel_pathlist_hook](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/optimizer/path/allpaths.c#L583-L590) использовать только обычный RTE_RELATION и реальные индексы из [списка, уже заблокированного планировщиком](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/optimizer/util/plancat.c#L213-L243). Пропустить hypothetical, объекты без хранения и [все временные отношения](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/utils/rel.h#L673-L708). При уже удерживаемой блокировке подойдут [relation_open(oid, NoLock)](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/common/relation.c#L47-L78) и relation_close с NoLock. Один набор измерений на отношение за выбор между путями. При [повторном использовании generic plan](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/cache/plancache.c#L1324-L1339) hook заново не вызывается.
2. Отдельная SQL-функция по regclass требует собственного AccessShareLock. Для индекса [сначала блокировать родительскую таблицу, перепроверить связь и ACL_SELECT на родителе](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/contrib/pg_prewarm/pg_prewarm.c#L113-L159). При недопустимости ожидания DDL использовать [ConditionalLockRelationOid](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/lmgr/lmgr.c#L141-L176) до открытия с NoLock и освободить свои блокировки в обратном порядке. Состояние кэша отражает активность других сеансов. Диагностику объявить VOLATILE, закрыть PUBLIC, давать только доверенной роли по образцу [pg_buffercache](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/contrib/pg_buffercache/pg_buffercache--1.2.sql#L19-L21). В публичном плане не раскрывать маски.
3. Пользовательский bigint проверить до приведения к [BlockNumber](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/storage/block.h#L18-L35). Для гарантии существования нужен диапазон `0 <= blk < nblocks`. Даже [валидный нулевой буфер за EOF возможен](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/buffer/bufmgr.c#L2938-L2948). Если размер уже достоверно известен, использовать его. Иначе один [RelationGetNumberOfBlocksInFork](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/buffer/bufmgr.c#L4668-L4700) на отношение может [открыть все сегменты](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/smgr/md.c#L1225-L1244). Открытие relcache и проверки прав также могут читать каталоги.
4. Внутренний цикл требует до 16 хеширований, 16 [условных захватов](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/lmgr/lwlock.c#L1314-L1361), 16 поисков и 16 чтений state. Одновременно удерживается один LWLock, дополнительная память постоянна. Гарантии в микросекундах нет из-за [повторов CAS](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/lmgr/lwlock.c#L774-L821), [цепочек коллизий](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/utils/hash/dynahash.c#L935-L970) и [пробуждения ожидающих при release](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/lmgr/lwlock.c#L1808-L1833).

## Что можно вывести

Это 16 последовательных наблюдений в shared_buffers. Ни один результат не определяет состояние файлового кэша ОС или число будущих физических чтений. При 16 известных адресах и хотя бы одном непробованном листе два состояния с одинаковыми масками могут различаться ровно наличием искомого листа. Для B-tree исключить блок 0 из оценки прогрева листьев. [Планировщик запрашивает высоту](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/optimizer/util/plancat.c#L491-L497), а [_bt_getrootheight при пустом rd_amcache сам читает метастраницу](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtpage.c#L649-L693).

Если номера не заданы, можно взять середины равных интервалов. Для heap `b = 0`, для B-tree `b = 1`, при `nblocks <= b` проб нет. Иначе `N = nblocks - b`, `m = min(16, N)`, `blk[i] = b + ((uint64)(2*i + 1) * N) / (2*m)` при `0 <= i < m`. Адреса различны, однако индексная выборка может включать внутренние и удалённые страницы. [RelOptInfo.pages у маленькой неанализированной heap может быть поднято до 10](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/table/tableam.c#L698-L735), поэтому для таких объектов проверить физический размер или отказаться от пробы. Бюджет 16 **на отношение** для heap и двух индексов означает до 48 попыток суммарно.

Для контроля фиксировать адреса до запуска, сравнить одинаковые первые исполнения после двух EXPLAIN без ANALYZE, повтор и частичный прогрев только одного из конкурирующих индексов. Сохранять маски отдельно по heap и каждому индексу. Пороги выбирать на обучающих запусках. Цену измерять в P+E против такого же hook без пробы с тем же фиксированным планом, пользу выбора плана проверять отдельно.
