# От двух карт TID к числу обращений в BitmapAnd

**При двух непустых входах перестановка сохраняет множество посещённых блоков heap.** Она может изменить число перепроверенных строк. Если первая карта пуста, исполнитель пропускает весь второй поиск. В архиве обе ситуации наблюдаются в одних и тех же таблицах. Отдельная задача для планировщика — предсказать, какие страницы пройдут пересечение. Даже при точном знании числа TID и последовательности номеров страниц каждого входа ответ зависит от совпадений смещений внутри страниц.

## Объект модели

PostgreSQL `9a96fa1fb5bb`. Запрос `SELECT id FROM t WHERE a=$1 AND id=$2`. Карта $A$ строится по `t_a(a)`, $I$ по `t_by_id(tenant_id,id)` без условия на первый ключ. Считаем один последовательный запуск до конца, без параллелизма, повторных сканирований и `LIMIT`. Фиксируем снимок MVCC, физическое состояние таблицы и индексов, последовательности TID, настройки и версию исполняемого кода. Сравнение порядков предполагает, что построение одного входа не меняет ни трассу, ни цену другого.

$B$ — сумма `Shared` и `Local`, `Hit` и `Read Blocks` в корне исполнения. Плату за планирование $P$ учитываем отдельно. [Инструментирование](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/executor/instrument.c#L60-L96) фиксирует разность счётчиков за время работы узла, включая дочерние вызовы. Повторный [hit](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/buffer/bufmgr.c#L1682-L1704) считается снова, а [групповое чтение](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/storage/buffer/bufmgr.c#L2156-L2166) учитывается по числу блоков. Складывать показания корня и потомков нельзя.

Для $X\in\{A,I\}$ определим величины полного запуска входа, даже если по конкретному порядку до него не дошли.

* $b_X$ — B дочернего `Bitmap Index Scan`. Его можно измерить и в одиночном bitmap-плане при совпадении трасс. Цена прямого `Index Scan` включает обращения к heap и для этой величины не подходит.
* $S_X(p)$ — множество смещений TID на блоке $p$, полученных до огрубления. $D_X=\{p:S_X(p)\ne\varnothing\}$, $d_X=|D_X|$, $e_X=\mathbf1_{d_X=0}$. Дубли схлопываются. [btgetbitmap](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/nbtree/nbtree.c#L287-L322) добавляет TID с `recheck=false`, включая выдачу всех примитивных поисков, без проверки видимости в heap. Невидимый TID может сделать $e_X=0$ при пустом ответе SQL.
* $L_X\subseteq D_X$ — блоки с утраченной детализацией по смещениям, `lossy`. На остальных представленных блоках хранится точная маска, `exact`. Обе карты строятся [по отдельности со своим лимитом](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/executor/nodeBitmapIndexscan.c#L82-L122). Один lossy-бит представляет ровно один блок, а не все страницы [группы из BLCKSZ / 32 блоков](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/nodes/tidbitmap.c#L50-L98).

## Пересечение по блокам

[MultiExecBitmapAnd](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/executor/nodeBitmapAnd.c#L130-L169) целиком получает первый результат, затем для каждого следующего изменяет первый на месте. Проверка [tbm_is_empty](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/nodes/tidbitmap.c#L672-L679) идёт после каждого входа. Для двух входов пустое пересечение двух непустых карт экономит только heap. `Actual Rows` самого `BitmapAnd` всегда инструментируется нулём.

Для блока, присутствующего в обеих картах, [tbm_intersect_page](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/nodes/tidbitmap.c#L595-L669) реализует следующие правила. При отсутствии блока хотя бы у одной стороны он удаляется.

| Первый вход $X$ | Второй $Y$ | Что остаётся | Перепроверка |
|---|---|---|---|
| exact | exact | $S_X(p)\cap S_Y(p)$, удалить блок при пустой маске | нет для этих двух B-tree |
| exact | lossy | $S_X(p)$, остаётся exact | да |
| lossy | exact | весь блок, остаётся lossy | да |
| lossy | lossy | весь блок | да |

Введём три множества и число посещений

$$
K=D_A\cap D_I,\qquad
J=\{p:S_A(p)\cap S_I(p)\ne\varnothing\},\qquad
Z=K\cap(L_A\cup L_I),
$$

$$
H=|J\cup Z|=|J|+|(K\setminus J)\cap(L_A\cup L_I)|.
$$

$J$ — блоки с общим физическим TID. $Z$ — блоки, требующие перепроверки. Они могут пересекаться. Формула прямо следует из четырёх строк таблицы и симметрична. Её границы $|J|\le H\le |K|\le\min(d_A,d_I)$. Само представление результата зависит от порядка

$$
\ell_{XY}=\text{Lossy Heap Blocks}_{XY}=|L_X\cap D_Y|,
\qquad
\text{Exact Heap Blocks}_{XY}=H-\ell_{XY}.
$$

Если известны обе перестановки и $J=\varnothing$, то $H=|Z|$ и число общих lossy-страниц равно $\ell_{AI}+\ell_{IA}-H$. В общем случае $0\le H-|J|\le\ell_{AI}+\ell_{IA}$. Значение $|J|$ можно взять из прогона без потери точности при тех же входных TID. Нулевой результат SQL сам по себе $J=\varnothing$ не доказывает.

[Итератор](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/nodes/tidbitmap.c#L1015-L1054) выдаёт страницы по номеру. Предполагаем, что они попадают в [границы сканирования](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/heap/heapam.c#L319-L349). [BitmapHeapScanNextBlock](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/heap/heapam_handler.c#L2532-L2653) получает буфер и учитывает блок, даже если нет видимых строк. При одном учтённом hit или read на выданную страницу получаем

$$
\boxed{B_{X\to Y}=b_X+(1-e_X)b_Y+H+\rho_{XY}}.
$$

$\rho_{XY}$ — остальные обращения вне обоих индексных узлов. В чистой модели они равны нулю. Проверка на плане — вычесть из B корня B фактически исполненных листьев и обе категории `Heap Blocks`. Вне чистой модели возможны, например, [обращения к visibility map при очистке](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/heap/pruneheap.c#L324-L337), TOAST или обращения из функций. При досрочном прекращении чтения родительским узлом число уже инициированных чтений тоже может отличаться от числа обработанных страниц. Равенство полных $B$ при перестановке требует ещё одинаковых $\rho$ и непустых входов либо одинаковой экономии от пропуска входа. Доказательство симметрии $H$ дано для **двух** входов.

**Если известны только числа потерявших точность страниц.** Пусть $j=|J|$, $f=|K|-j$, $\lambda_X=|L_X|$. Для двух неизвестных размещений

$$
\max(0,f-d_A+\lambda_A,f-d_I+\lambda_I)
\ \le\ H-j\ \le\ \min(f,\lambda_A+\lambda_I).
$$

На $f$ общих страницах без совпавшего TID каждая сторона может оставить точными не более $d_X-\lambda_X$ страниц. Отсюда нижняя граница. Верхняя следует из оценки мощности объединения. Если множества $L_X$ допускают произвольное размещение, обе границы достигаются. Для минимума совмещаем неизбежные потери на этих $f$ страницах, для максимума распределяем их с минимальным перекрытием. В реальном исполнении хеш-таблица дополнительно ограничивает возможные размещения.

## Перепроверки и память

Пусть $v_p$ — число видимых строк блока, $v_p(S)$ — число видимых результатов поиска по указанным корневым смещениям с обходом HOT. На lossy-блоке проверяются все нормальные указатели, на exact — маска. [Исполнитель](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/executor/nodeBitmapHeapscan.c#L184-L210) повторяет условие только для видимых кандидатов при `recheck`. Число вызовов проверки равно

$$
W_{XY}=\sum_{p\in Z}
\begin{cases}
v_p,&p\in L_X,\\
v_p(S_X(p)),&p\notin L_X .
\end{cases}
$$

`Rows Removed by Index Recheck` показывает $R_{XY}=W_{XY}-\sum_{p\in Z}z_p$, где $z_p$ — число прошедших повторное условие на блоке. Для данной конъюнкции без дополнительных фильтров $z_p$ совпадает с числом ответов на этом блоке. Поэтому $R_{AI}-R_{IA}=W_{AI}-W_{IA}$. Если $v_p=r$ и обе точные исходные маски на любой общей странице дают по $q$ видимых строк, то

$$
R_{AI}-R_{IA}=(r-q)(\ell_{AI}-\ell_{IA}).
$$

Меньший $W$ полезен для оценки CPU. Из него одного нельзя вывести время запроса или число логических чтений.

Начальный порог [tbm_calculate_entries](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/nodes/tidbitmap.c#L1551-L1566) равен числу записей, помещающихся в `work_mem` с учётом двух указателей на запись и ограничений на минимум и максимум. На x86-64 с указателем 8 байт для 8 и 32 КиБ [максимумы числа смещений](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/access/htup_details.h#L759-L771) равны 291 и 1169. [Структура записи](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/nodes/tidbitmap.c#L65-L98) занимает 48 и 160 байт. При `work_mem=64kB` пороги равны 1024 и 372. Если $d_X$ не превышает порога, данный B-tree сохранит все смещения. При переполнении [tbm_add_tuples](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/nodes/tidbitmap.c#L409-L440) вызывает [tbm_lossify](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/nodes/tidbitmap.c#L1371-L1434). Цель — уменьшить число записей до половины порога. При невозможности порог может вырасти. Точное множество $L_X$ зависит от размещения в хеш-таблице и последовательности добавлений.

**Совпадающие последовательности номеров блоков.** Если оба B-tree выдают одинаковую последовательность номеров блоков с повторами, при одинаковой памяти и реализации $L_A=L_I$. Доказательство по индукции по добавлениям. [Ключ таблицы](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/nodes/tidbitmap.c#L232-L243) — номер блока. На каждом шаге поиск записи, изменение числа записей и выбор огрубляемых страниц одинаковы. Смещение влияет на точную битовую маску, но выбор страницы для [преобразования в lossy](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/nodes/tidbitmap.c#L1299-L1365) эту маску не читает. Равенства одних лишь множеств $D_A=D_I$ для этого вывода недостаточно.

## Когда окупается второй вход

При $\rho=0$ одиночный bitmap стоит $b_X+d_X$. Если оба входа непусты, пересечение строго дешевле обоих одиночных bitmap тогда и только тогда, когда одновременно

$$
b_I<d_A-H,\qquad b_A<d_I-H.
$$

Каждая правая часть — сколько посещений heap удастся убрать у соответствующего одиночного плана. Это не сравнение с прямым `Index Scan`. У него [смена блока вызывает ReadBuffer](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/access/heap/heapam_indexscan.c#L626-L658), поэтому повторное появление блока после других блоков может стоить ещё одно обращение.

Цена перестановки с учётом пустых карт при $\rho=0$ равна

$$
B_{A\to I}-B_{I\to A}=e_I b_A-e_A b_I.
$$

В среднем $A$ выгоднее первым при $\mathbb E[e_A b_I]>\mathbb E[e_I b_A]$. При постоянных положительных $b$ это сравнение $\Pr(e_A=1)/b_A$ с $\Pr(e_I=1)/b_I$. При переменных ценах нужны условные средние цены пропущенных поисков. Их нельзя восстановить по единственному плану с пропущенным входом.

## Проверка на сохранённых планах

Использованы вторые записанные исполнения `base`, метка повторения `1`, принудительные пути `ba`, `bi`, `ai`, `ia`. Источники — `evidence/bitmap_control-*.json.gz` и `evidence/bitmap_layout-*.json.gz`. В первой серии 12 таблиц × 5 ключей × 2 лимита памяти, во второй 18 × 6 × 2. Для каждой точки сверены суммы листьев, счётчики страниц, совпадение исполненных листьев с одиночными контролями и обе перестановки.

| Серия | Точек | Планы с $\rho=0$ / всего | Пропущено вторых входов | Точек с разным B | Точек с разным R |
|---|---:|---:|---:|---:|---:|
| control | 120 | 480 / 480 | 48 | 20 | 13 |
| layout | 216 | 864 / 864 | 36 | 36 | 38 |

Во всех 336 парах $H$ совпало. B расходилось только на пустом первом входе. Это проверка разложения на фиксированных трассах. Доступ к $b_X$, $S_X$ и $L_X$ во время планирования из него не следует.

**Два направления потери точности.** В `bitmap_control-b32-w968-k1-n18000` при 64 КиБ на X один видимый результат на странице из 16 строк. При Y ситуация обращается. В таблице тройка означает число exact-блоков, lossy-блоков и отсеянных при перепроверке строк.

| Ключ | $b_A+b_I$ | $A\to I$ | $I\to A$ | B обоих | B одиночных карт A и I |
|---|---:|---|---|---:|---|
| X | 8 + 6 | 0, 1, 15 | 1, 0, 0 | 15 | 1134 и 7 |
| Y | 4 + 7 | 1, 0, 0 | 0, 1, 15 | 12 | 5 и 1133 |
| C | 8 + 7 | 1, 0, 8 | 0, 1, 16 | 16 | 1134 и 1133 |

На C обе карты получили по 18 000 TID. Общих TID нет. При 16 МиБ обе точные карты дали $H=0$, $B=15$. При 64 КиБ общая страница стала lossy на стороне I. При A первым восемь строк отсеяны на странице, отмеченной в EXPLAIN как **exact**. При I первым отсеяны все 16.

**Ранний выход.** В `bitmap_layout-b8-w320-k45-n3600-striped` для `absent` карта A пуста, I содержит 3600 TID. Порядок AI стоит 4, IA стоит $92+4=96$. В `bitmap_control-b8-w1000-k225-n18000` на ключе `A` пусты обе карты. Измерено 6 и 225 соответственно. В обоих случаях у пропущенного узла `Actual Loops = 0`. Если пуста только I, формула даёт симметричный выигрыш $b_A$ для IA.

## Граница выбора при неизвестном пересечении

В `bitmap_layout-b8-w320-k45-n3600-striped` ключи `full`, `partial`, `one` и `zero` дают по 3600 входных TID с каждой стороны. По `aux.tids` при сортировке A по TID, I по `(tenant_id,TID)` последовательности **номеров блоков каждого индекса** совпадают между четырьмя ключами. Меняются смещения. Стоимость листьев 9 и 92, каждого одиночного пути по A — 3609, по I — 3692, `Seq Scan` — 7200.

| Ключ | Общих TID | $H$ при 16 МиБ | B при 16 МиБ | $H$ при 64 КиБ | B при 64 КиБ |
|---|---:|---:|---:|---:|---:|
| full | 3600 | 3600 | 3701 | 3600 | 3701 |
| partial | 450 | 450 | 551 | 3490 | 3591 |
| one | 1 | 1 | 102 | 3474 | 3575 |
| zero | 0 | 0 | 101 | 3474 | 3575 |

Для `zero` при 64 КиБ $\ell_{AI}=3107$, $\ell_{IA}=2615$. Общих lossy-страниц $3107+2615-3474=2248$. При шести видимых строках и одной исходной ссылке от каждой стороны $R_{AI}=3474+5\cdot3107=19009$, $R_{IA}=3474+5\cdot2615=16549$. Проверка разности $R$ прошла во всех 48 точках `striped` с четырьмя частыми парами. Для страниц 32 КиБ там $r=24$, $q=2$.

Для сравнения в `b8-w320-k1-n3600-striped` на `zero` обе последовательности блоков одинаковы и между сторонами. При 64 КиБ $H=3107$. Расчёт с независимым равномерным выбором по 3107 lossy-страниц из 3600 дал бы $3600-493^2/3600\approx3532{,}49$. Считать огрубление независимым нельзя даже при точном знании обеих мощностей.

**Локальный минимакс.** Для четырёх пар с `k45` рассмотрим детерминированное правило, видящее лишь одинаковые для них признаки выше и лимит памяти. Лучший одиночный план стоит $M=3609$, пересечение $F+H$ при $F=101$. Выбирать пересечение по фактическому B выгодно при $H<3508$. Если возможны оба края $H\in[h_-,h_+]$, худшие отношения к лучшему плану равны

$$
Q_{\cap}=\max(1,(F+h_+)/M),\qquad
Q_{1}=\max(1,M/(F+h_-)).
$$

Достаточно взять крайние $H$ по монотонности отношения. При 16 МиБ минимакс выбирает пересечение, $3701/3609\approx1{,}0255$ против $3609/101\approx35{,}73$. При 64 КиБ выбирает одиночный A, $3609/3575\approx1{,}0095$ против $3701/3609\approx1{,}0255$. Это предел для указанного сигнала и измеренных альтернатив. Значения параметров, сведения о совместных частотах или выборка смещений могут различить состояния. Их получение требует отдельного учёта $P$.

В [cost_bitmap_and_node](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/optimizer/path/costsize.c#L1166-L1195) перемножаются селективности и суммируются цены входов. [compute_bitmap_pages](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/optimizer/path/costsize.c#L6811-L6884) сравнивает с порогом памяти оценку страниц результата. В примере `zero` фактический результат точного пересечения пуст, хотя обе карты теряют смещения **до** пересечения. Даже идеальная оценка совместной частоты SQL здесь не устраняет ошибку по $H$. Для оценки нужны раздельные размеры входов, общие блоки, общие физические TID и зависимость огрубления двух карт.

## Независимое воспроизведение из физических TID

По всем 18 архивам `bitmap_layout` можно восстановить обе lossy-маски без обращения к серверу. Ниже Python 3.9+ воспроизводит порядок заполнения таблицы по [номеру блока](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/common/hashfn.h#L91-L102), её [рост](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/lib/simplehash.h#L499-L607), [вставку](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/lib/simplehash.h#L614-L775), [удаление](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/lib/simplehash.h#L875-L920) и [обратное сканирование](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/lib/simplehash.h#L1027-L1074). Начальные 256 ячеек получаются из [запроса 128 записей](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/backend/nodes/tidbitmap.c#L301-L324) с [поправкой на заполнение](https://github.com/postgres/postgres/blob/9a96fa1fb5bb237355a81ae9580365c4193bb0fe/src/include/lib/simplehash.h#L454-L471) и округлением вверх до степени двойки. Модель ограничена этими размерами блоков, 64-разрядным ABI и трассами без роста самой хеш-таблицы внутри шага огрубления, что контролирует `assert`.

Входы для $H$, $\ell$ и $R$ — `aux.tids`, структура загрузки, размер страницы и `work_mem`. Все версии в этой серии живые, каждый блок содержит ровно 6 или 24 строки согласно укладке и размеру таблицы. Для полного B дополнительно берутся только $b_A,b_I$ из листьев **одиночных** карт. По самой выдаче TID цену обхода B-tree восстановить нельзя. Расчёт совпал с четырьмя счётчиками в 864 планах. Совпадение агрегатов само по себе не доказывает тождество каждой внутренней маски.

Отдельно проверены **все 456 множеств номеров lossy-блоков** на архивах `bitmap_loss-*.json.gz`. Там сохранён результат вызова штатной реализации PG по одной карте за раз. Проверка не использует его для построения предсказаний. Включены 24 дополнительные карты на соседних значениях памяти для `zero` в укладке `striped`.

Для порогов в этой серии достаточно вычислить $\lceil d_X (\mathrm{sizeof}(\mathrm{PagetableEntry})+16)/1024\rceil$ КиБ. При 3600 страницах по 8 КиБ порог равен 225 КиБ, при 1800 страницах по 32 КиБ — 310 КиБ. На `k1` при переходе с 224 до 225 КиБ $H$ падает с 1821 до нуля, B с 1840 до 19. При переходе с 309 до 310 КиБ $H$ падает с 902 до нуля, B с 911 до 9. У обоих входов те же TID. Непрерывная поправка по количеству совместных строк такой скачок не описывает.

### Почему больше памяти иногда даёт больше обращений

**Оба предсказанных роста B подтвердились в PostgreSQL без патча.** Для первого контрпримера (`b8-k1-holes`) блок равен 8 КиБ. Оба потока идут по возрастанию $p$ от 1 до 1254, пропуская кратные 256. У A только смещение 1, у I только 2. Получается 1250 общих блоков, общих TID нет. Входы теряют точность синхронно, поэтому $H=|L_A|=|L_I|$.

При 64 КиБ первая потеря точности наступает на записи 1025. Воспроизведение ниже даёт 512 оставшихся записей, включая пять заголовков групп. Ещё 225 страниц помещаются без второго переполнения. Итого $H=1250-(512+225-5)=518$. При 65 КиБ первое переполнение на записи 1041, остаётся 520 записей, пять из них заголовки. Ещё 209 страниц помещаются. Получаем $H=1250-(520+209-5)=526$. Обе карты только один раз снижают число записей до половины порога. При повышении лимита эта операция наступает позже и убирает больше точных масок. При фиксированной цене листьев B растёт на восемь.

Второе предсказание получено по TID `b8-w320-k45-n3600-striped` для ключа `zero`. Новые измерения `base` из `notes/tbm_curve.py` дали следующие результаты для обоих порядков.

| Таблица | Память, КиБ | Предсказано и измерено $H$ | $b_A+b_I$ | Измерено B |
|---|---:|---:|---:|---:|
| b8-k1-holes | 64 → 65 | 518 → 526 | 4 + 6 | 528 → 536 |
| b8-k45-striped | 75 → 76 | 3157 → 3234 | 9 + 92 | 3258 → 3335 |

Для всех пяти архивов `evidence/tbm_curve-*.json.gz` по сохранённым TID рассчитаны числа exact- и lossy-страниц и строк, отсеянных при перепроверке. Все три счётчика совпали с измерениями в 356 планах `base` (178 точек, два порядка, второе записанное исполнение). При фиксированной для каждой таблицы цене листьев B выросло в 88 из 121 проверенных переходов на соседний лимит +1 КиБ. Доля относится к выбранной сетке, в которой специально сгущены точки у порогов. Эти планы проверены отдельно от 456 сравнений масок выше.

<details>
<summary>Проверка из каталога work/next, без сервера и дополнительных пакетов</summary>

```python
from collections import Counter
from functools import cache
from pathlib import Path
import gzip, json

@cache
def bucket_hash(x):
    x = ((x ^ (x >> 16)) * 0x85ebca6b) & 0xffffffff
    x = ((x ^ (x >> 13)) * 0xc2b2ae35) & 0xffffffff
    return x ^ (x >> 16)

def loss(pages, block, kb):
    limit = kb * 1024 // {8: 64, 32: 176}[block]
    if len(set(pages)) <= limit:
        return set()
    span = block * 32
    slots = [None] * 256
    n = start = 0
    headers, lossy = set(), set()

    def grow():
        nonlocal slots
        old = slots
        slots = [None] * (2 * len(old))
        cut = next(i for i, key in enumerate(old)
                   if key is None or bucket_hash(key) % len(slots) == i)
        for key in old[cut:] + old[:cut]:
            if key is None:
                continue
            i = bucket_hash(key) % len(slots)
            while slots[i] is not None:
                i = (i + 1) % len(slots)
            slots[i] = key

    def insert(key):
        nonlocal n
        if n >= int(0.9 * len(slots)):
            grow()
        size = len(slots)
        i = bucket_hash(key) % size
        distance = 0
        while slots[i] is not None:
            if slots[i] == key:
                return False
            if distance > (i - bucket_hash(slots[i])) % size:
                j = (i + 1) % size
                moves = 0
                while slots[j] is not None:
                    j = (j + 1) % size
                    moves += 1
                if moves > 150 and n >= 0.1 * size:
                    grow()
                    return insert(key)
                while j != i:
                    slots[j] = slots[j - 1]
                    j = (j - 1) % size
                break
            distance += 1
            i = (i + 1) % size
            if distance > 25 and n >= 0.1 * size:
                grow()
                return insert(key)
        slots[i] = key
        n += 1
        return True

    for p in pages:
        if p in lossy:
            continue
        insert(p)
        if p in headers:
            lossy.add(p)
        if n <= limit:
            continue
        size = len(slots)
        for step in range(size):
            j = (start - step) % size
            q = slots[j]
            if q is None or q % span == 0:
                continue
            next_start = (j - 1) % size
            while True:
                k = (j + 1) % size
                if slots[k] is None or bucket_hash(slots[k]) % size == k:
                    break
                slots[j] = slots[k]
                j = k
            slots[j] = None
            n -= 1
            header = q - q % span
            if not insert(header) and header not in headers:
                lossy.add(header)
            assert size == len(slots)
            headers.add(header)
            lossy.add(q)
            if n <= limit // 2:
                start = next_start
                break
        if n > limit // 2:
            limit = 2 * n
    return lossy

def B(node):
    return sum(node[f"{place} {op} Blocks"]
               for place in ("Shared", "Local") for op in ("Hit", "Read"))

keys = dict(full=(1, 1), partial=(2, 2), one=(4, 4), zero=(1, 2),
            rare=(6, 6), absent=(900000, 1))
checks = 0
for path in sorted(Path("evidence").glob("bitmap_layout-*.json.gz")):
    raw = json.loads(gzip.decompress(path.read_bytes()))
    block = raw["params"]["block"]
    rows = {8: 6, 32: 24}[block]
    table = next(x for x in raw["physical"] if x["relname"] == "t")
    assert table["relpages"] * rows == raw["params"]["rows"] == 43200
    part = next(x for x in raw["parts"] if x["v"] == "base")
    plans = {(kb, arm, key): doc["Plan"]
             for (kb, arm, key, rep, _), doc in zip(raw["labels"], part["plans"])
             if rep == 1}
    tids = raw["aux"]["tids"]
    for key, (a, i) in keys.items():
        left = sorted((p, o) for p, o, t, g, j in tids if g == a)
        right = [(p, o) for t, p, o in sorted(
                 (t, p, o) for p, o, t, g, j in tids if j == i)]
        joint = Counter(p for p, o in set(left) & set(right))
        for kb in (64, 16384):
            A, I = ([p for p, o in stream] for stream in (left, right))
            LA, LI = (loss(s, block, kb) for s in (A, I))
            Z = set(A) & set(I) & (LA | LI)
            H = len(set(joint) | Z)
            cost = {x: B(plans[kb, "b" + x, key]["Plans"][0]) for x in "ai"}
            for arm, stream, L in (("ba", A, LA), ("bi", I, LI),
                                   ("ai", A, LA), ("ia", I, LI)):
                counts = Counter(stream)
                if arm[0] == "b":
                    h, test, passed = len(counts), L, counts
                    b = cost[arm[1]]
                else:
                    h, test, passed = H, Z, joint
                    b = cost[arm[0]] + (cost[arm[1]] if stream else 0)
                ell = len(L & test)
                removed = sum((rows if p in L else counts[p]) - passed[p]
                              for p in test)
                plan = plans[kb, arm, key]
                observed = (plan["Exact Heap Blocks"], plan["Lossy Heap Blocks"],
                            plan["Rows Removed by Index Recheck"], B(plan))
                assert observed == (h - ell, ell, removed, b + h), (path, key, arm, kb)
                checks += 1
assert checks == 864
print(checks)

masks = 0
for path in sorted(Path("evidence").glob("bitmap_loss-*.json.gz")):
    raw = json.loads(gzip.decompress(path.read_bytes()))
    block = raw["params"]["block"]
    tids = raw["aux"]["tids"]
    rows = {8: 6, 32: 24}[block]
    assert set(raw["aux"]["perpage"]) == {rows}
    ref = path.with_name(path.name.replace("bitmap_loss-", "bitmap_layout-"))
    assert tids == json.loads(gzip.decompress(ref.read_bytes()))["aux"]["tids"]
    for label, doc in zip(raw["labels"], raw["parts"][0]["plans"]):
        if label[0] != "witness":
            continue
        _, key, arm, budgets = label
        a, i = keys[key]
        if arm == "a":
            stream = sorted(p for p, o, t, g, j in tids if g == a)
        else:
            stream = [p for t, p in sorted((t, p) for p, o, t, g, j in tids if j == i)]
        for kb, witness in zip(budgets, doc["Plan"]):
            observed = set(witness["pages"])
            assert loss(stream, block, kb) == observed, (path, key, arm, kb)
            masks += 1
assert masks == 456
print(masks)

pages = [p for p in range(1, 1255) if p % 256]
for kb, expected in ((64, 518), (65, 526)):
    L = loss(pages, 8, kb)
    assert len(L) == expected and len({p // 256 for p in L}) == 5

path = Path("evidence/bitmap_layout-b8-w320-k45-n3600-striped.json.gz")
tids = json.loads(gzip.decompress(path.read_bytes()))["aux"]["tids"]
A = sorted(p for p, o, t, g, j in tids if g == 1)
I = [p for t, p in sorted((t, p) for p, o, t, g, j in tids if j == 2)]
for kb, expected in ((75, 3157), (76, 3234)):
    assert len((loss(A, 8, kb) | loss(I, 8, kb)) & set(A) & set(I)) == expected
```
</details>
