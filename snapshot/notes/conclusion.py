"""Recompute the short end report from completed, validated trials."""
import sys,json,os,gzip,math,re,zipfile
from pathlib import Path
from statistics import mean
if __package__:
    from . import holdout_review as h,coverage as cover
else:
    import holdout_review as h
    from notes import coverage as cover
ROOT=h.ROOT
def fmt(x,d=0):return f'{x:,.{d}f}'.replace(',',' ').replace('.',',')
def report(tests):
    pairs=h.usable(tests)
    assert tests and pairs
    with zipfile.ZipFile(ROOT/'baseline.zip')as b:
        assert b.read('btcost-lab/formulas.md').rstrip()+b'\n'==(ROOT/'notes/formulas.md').read_bytes()
    loss=h.witness(pairs);best=h.witness(pairs,'base',False)
    worst=max(pairs,key=lambda q:q[2]['btmiss']['regret'])
    by,wl=h.compare(pairs,'base')
    g,lo,hi=h.bootstrap([mean(z)for z in by.values()])
    count=sum(1 for r in tests if r['novel'])
    ordinary=changed=cost=forced=shapes=0
    for r in tests:
        raw=json.loads(gzip.decompress((ROOT/'records'/(r['id']+'.json.gz')).read_bytes()))
        for key in raw['plans']['base']:
            diff,_=cover.compare(h.protocol,raw,key,'project')
            if '_force_'in key:
                forced+=1;shapes+=diff['shape']
            else:
                ordinary+=1;changed+=diff['shape'];cost+=diff['total']
    assert ordinary==sum(len(r['scores'])for r in tests)
    assert ordinary>=len(pairs)
    labels=['base','v2','tail','locality','center','hedge','project','btmiss']
    scores={v:h.aggreg(pairs,v)for v in labels}
    sum_min=min(scores[v][0]for v in labels)
    min_names=', '.join(v for v in labels if scores[v][0]==sum_min)
    old=h.compare(pairs,'project')[1]
    def case(w):
        r,k,z=w;a=z['btmiss'];b=z['base']
        return f"[{r['id']}](../records/{r['id']}.json.gz) {k} · {r['block']} КиБ | {b['path']} · {b['b']} | {a['path']} · {a['b']} | {a['best']}"
    n=sum(1 for p in (ROOT/'summaries').glob('t*.json') if p.stem<=tests[-1]['id'])
    assert n==int(tests[-1]['id'][1:])+1
    lines=['# btcostestimate() · что удалось оптимизировать','',
           '**Оставить project как контроль для следующей итерации. Не переносить весь экспериментальный патч в рабочий PostgreSQL.** На проверенных данных основную экономию дают уже существующие в project изменения. Отдельная поправка btmiss помогает на массовых новых ключах и может увеличить задержку при том же числе буферных обращений.','',
           '[Интерактивная проверка](explorer.html) · [Математическая модель](model-results.md) · [Исходные формулы](formulas.md) · [Отложенная серия](holdout-results.md) · [Все испытания](../results.md)','',
           '## Проверка после заморозки','',
           f"PostgreSQL 20devel 9a96fa1fb5bb, Linux x86-64, страницы 8 и 32 КиБ. В основной серии {fmt(n)} загрузок, включая повторные опыты. После [заморозки](../frozen.json) — {len(tests)} загрузок, {len(pairs)} допустимых запросов из {ordinary}. Для {count} загрузок сочетание параметров не встречалось в поиске даже после исключения seed. Последняя запись {tests[-1]['id']}, {tests[-1]['created']}.",'',
           'B — попадания и чтения буферов у корня EXPLAIN ANALYZE. R — отношение B к наименьшему B среди измеренных вариантов того же запроса на той же сборке. Все строки таблицы используют одинаковые запросы.','',
           '| Сборка | Сумма B | p95 R | max R | Лучше / равно / хуже base |',
           '|---|---:|---:|---:|---:|']
    for v in labels:
        b,p,m,*_=scores[v];delta=[z[v]['b']-z['base']['b']for _,_,z in pairs]
        a=sum(x<0 for x in delta);c=sum(x>0 for x in delta)
        mark='—'if v=='base'else f'{a} / {len(delta)-a-c} / {c}'
        lines.append(f'| {v} | {fmt(b)} | {fmt(p,3)} | {fmt(m,3)} | {mark} |')
    lines+=['',
        f"У заранее выбранного btmiss сумма B ниже base на {fmt(100*(1-scores['btmiss'][0]/scores['base'][0]),2)}%. Её сильно меняют единичные дорогие сканирования. При равном весе загрузок геометрическое среднее отношения B к base равно **{fmt(g,4)}**. Описательный 95% интервал по 5 000 перевыборок целых загрузок составляет {fmt(lo,4)}…{fmt(hi,4)}. Это оценка для лабораторного генератора. Переводить её в ускорение запросов нельзя.",'',
        f"Минимальная сумма B у {min_names} ({fmt(sum_min)}). Целевой вариант после просмотра данных не менялся. Относительно project у btmiss по B {old[0]} улучшений, {old[1]} равенств и {old[2]} ухудшений. Форма плана отличалась в {changed} из {ordinary} свободных и {shapes} из {forced} принудительных пар, полная цена свободного плана — в {cost}. [Проверка покрытия](coverage.md) объясняет, почему добавка редко получает шанс сработать.",'',
        '## Три запроса для проверки вывода','',
        '| Критерий | Опыт | base · B | btmiss · B | Минимум у btmiss |',
        '|---|---|---|---|---:|',
        '| Наибольший выигрыш к base | '+case(best)+' |',
        '| Наибольшая потеря к base | '+case(loss)+' |',
        '| Худшее R у btmiss | '+case(worst)+' |','',
        'На [зеркальных повторах](extreme-results.md) t002815 у обновлённого ключа принудительный переход с поиска по коду на поиск по версии снизил время вызова с 163,90 до 101,60 мкс. У t002863 рост с 3 до 10 обращений для неизменённого ключа не дал устойчивого замедления. В [паре на одном листе](horizon-results.md) 65 TID привели на 3 и 65 страниц heap. Пересечение индексов дало 6 обращений вместо 4 и 66, но проиграло обычному Index Scan по времени на обоих ключах во всех 18 сравнениях медиан.','',
        '## Где проходит граница применения','',
        'В [отдельной серии роста](refresh-results.md) при старой статистике в auto добавка btmiss сократила сумму B с 31 258 до 14 592. Из 84 запросов улучшились 12, ухудшились 24. После ANALYZE получено по 1 868 у обеих сборок. На P4 при 160 кругах по 14 запросов время с учётом ANALYZE снизилось с 916,91 до 578,93 мс у btmiss, на P0 и P3 за 160 кругов обновление не окупилось. Эти замеры не включены в таблицу выше.','',
        'Оценивать нужно цену полного пути с учётом состояния версий, размещения TID и последствий для повторных запросов. При другой доле обновлённых ключей [решение меняется](robust.md). Измерения выполнены в изолированной виртуальной машине. Для переноса на рабочие системы нужны проверки на их данных, накопителях и параллельной нагрузке.','',
        '[project](../project.patch), [btmiss](../btmiss.patch) и [btmissonly](../btmissonly.patch) применяются по отдельности к чистой версии. У project и btmiss на 8 КиБ пройдены 243 из 243 штатных тестов, на 32 КиБ остались 30 несовпадений с ожидаемым выводом. Полный diff совпал с базовым. [Проверка сборок](build-review.md).','',
        'Из корня распакованного архива запустить `python -B audit.py`, `python -B notes/holdout_review.py --verify` и `python -B notes/conclusion.py --verify`. Данные и патчи доступны локально.','']
    return '\n'.join(lines)
def deliver(body):
    def link(m):
        k=m.group(1)
        if k.startswith('https://'):return m.group(0)
        if k=='explorer.html':return '](btcost-explorer.html)'
        if k=='holdout-results.md':return '](btcost-holdout.md)'
        if k=='../results.md':return '](btcost-live.md)'
        if k=='model-results.md':return '](btcost-model.md)'
        if k=='formulas.md':return '](btcost-formulas.md)'
        if k.endswith('.patch'):return ']('+Path(k).name+')'
        path=(ROOT/'notes'/k).resolve()
        return '](../work/next/'+path.relative_to(ROOT).as_posix()+')'
    return re.sub(r'\]\(([^)]+)\)',link,body)
def check_links(body,folder):
    for name in re.findall(r'\]\(([^)]+)\)',body):
        if not name.startswith('https://'):assert (folder/name).is_file(),name
if __name__=='__main__':
    tests=h.load();body=report(tests)
    path=ROOT/'notes/conclusion.md'
    if '--write'in sys.argv:
        check_links(body,path.parent)
        path.write_bytes(body.encode())
        if ROOT.parent.name=='work':
            folder=ROOT.parents[1]/'outputs'
            for rel,name in [('notes/formulas.md','btcost-formulas.md'),('project.patch','project.patch')]:
                dst=folder/name
                if dst.exists():assert dst.read_bytes()==(ROOT/rel).read_bytes()
                else:dst.write_bytes((ROOT/rel).read_bytes())
            visible=deliver(body)
            check_links(visible,folder)
            (folder/'btcost-final.md').write_bytes(visible.encode())
    elif '--verify'in sys.argv:
        check_links(body,path.parent)
        assert path.read_bytes()==body.encode()
        print('OK paired report',len(tests))
    else:
        sys.stdout.reconfigure(encoding='utf-8')
        print(body)
