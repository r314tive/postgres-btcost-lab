"""Table-level paired analysis as committed in notes/holdout-spec.md.
Use after audit.py. No server, exit codes, sampling or candidate changes.
"""
from pathlib import Path
from collections import defaultdict, Counter
from statistics import mean
import random,math,json,gzip,sys,hashlib,os
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import protocol
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def setting(r):
    return r['block'],tuple(sorted((k,x)for k,x in r['params'].items()if k!='seed'))
def load():
    frozen=read(ROOT/'frozen.json')
    assert frozen['target']=='btmiss'
    assert all(sha(ROOT/f)==h for f,h in frozen['protocol'].items())
    assert all(sha(ROOT/(v+'.patch'))==h for v,h in frozen['hashes'].items())
    old=set();tests=[]
    for f in sorted((ROOT/'summaries').glob('t*.json')):
        r=read(f)
        if r['kind']!='blind':
            assert not tests
            old.add(setting(r))
            continue
        assert r['patches']==dict(base='9a96fa1fb5bb',**frozen['hashes'])
        assert r['focus']==frozen['target'] and sorted(r['order'])==sorted(frozen['versions'])
        _,q=protocol.spec(len(tests),'blind',[])
        assert all(r[k]==w for k,w in q.items())
        data=json.loads(gzip.decompress((ROOT/'records'/(r['id']+'.json.gz')).read_bytes()))
        assert data['order']==r['order'] and data['patches']==r['patches']
        assert protocol.score(data)==r['scores']
        tests.append(dict(r,novel=setting(r)not in old))
    return tests
def usable(tests):
    return [(r,q,z)for r in tests for q,z in r['scores'].items()if all(v['valid']for v in z.values())]
def pct(a,q):return sorted(a)[math.ceil(len(a)*q)-1]
def f(v,n=3):return f'{v:.{n}f}'.replace('.',',')
def aggreg(pairs,v):
    a=[z[v]for _,_,z in pairs]
    return (sum(x['b']for x in a),pct([x['regret']for x in a],.95),
           max(x['regret']for x in a),sum(x['planning']for x in a),sum(x['ms']for x in a))
def bootstrap(table):
    # The unit of resampling is a load, including its whole set of queries.
    a=list(table);n=len(a);g=math.exp(mean(a))
    rng=random.Random(1228)
    if min(a)==max(a):return g,g,g
    r=sorted(math.exp(math.fsum(rng.choices(a,k=n))/n)for _ in range(5000))
    return g,r[124],r[4874]
def compare(pairs,ref):
    rows=defaultdict(list)
    for r,q,z in pairs:rows[r['id']].append(math.log(z['btmiss']['b']/z[ref]['b']))
    wins=sum(x<0 for a in rows.values()for x in a)
    losses=sum(x>0 for a in rows.values()for x in a)
    return rows,(wins,len(pairs)-wins-losses,losses)
def witness(pairs,ref='base',high=True):
    # Stable ties by first trial in order.
    return (max if high else min)(pairs,key=lambda z:z[2]['btmiss']['b']/z[2][ref]['b'])
def explain(w,ref):
    r,q,z=w;u=z['btmiss'];v=z[ref]
    key=r['id']
    return (f"[{key}](../records/{key}.json.gz) {q}, {r['block']} КиБ, {r['params']['mode']}. "
            f"{ref} выбрал {v['path']} с B={v['b']}, btmiss выбрал {u['path']} с B={u['b']}. "
            f"Отношение {f(u['b']/v['b'],6 if u['b']*100<v['b'] else 3)}. Измеренный минимум у btmiss равен {u['best']}.")
def produce(tests):
    if not tests:raise RuntimeError('No completed held-out load')
    allpairs=usable(tests)
    invalid=[r['id']+' '+q+' '+v for r in tests for q,z in r['scores'].items()for v,a in z.items()if not a['valid']]
    fam=lambda r:r['params']['family']
    areas=[('Все',allpairs),('wide',[z for z in allpairs if fam(z[0])=='wide']),
           ('versions',[z for z in allpairs if fam(z[0])=='versions']),
           ('Вне поиска по конфигурации',[z for z in allpairs if z[0]['novel']])]
    exact=[(title,a)for title,a in areas if a]
    groups=defaultdict(list)
    for r,q,z in allpairs:groups[q+' · '+r['params']['mode']].append((r,q,z))
    lines=['# Контроль после заморозки кода','',
        f"Срез {tests[0]['id']} … {tests[-1]['id']}, {tests[-1]['created']}. "
        f"Загрузок {len(tests)}, допустимых запросов {len(allpairs)} из {sum(len(r['scores'])for r in tests)}. "
        f"До контроля не встречались параметры {sum(r['novel']for r in tests)} загрузок, если игнорировать seed. "
        f"Разных сочетаний без seed в контроле {len(set(map(setting,tests)))}.",'',
        'Кандидат btmiss и контрольные реализации зафиксированы в [frozen.json](../frozen.json). '
        'Порядок анализа описан [до проверки](holdout-spec.md). Все числа пересчитывает [скрипт](holdout_review.py).',
        '',('Нет исключённых запросов.'if not invalid else 'Не подтверждены принудительные пути у '+', '.join(invalid)+'.'),'',
        '## Суммарная работа и выбор пути','',
        'B складывает попадания и чтения буферов у корня EXPLAIN. R делит B на лучшее измеренное B на этом запросе внутри той же сборки. '
        'Время планирования и исполнения — сумма разовых измерений EXPLAIN в мс. Это диагностические замеры без сети и клиентского таймера.','',
        '| Выборка | Сборка | Σ B | p95 R | max R | Планирование | Исполнение |',
        '|---|---|---:|---:|---:|---:|---:|']
    for title,pairs in exact:
        for v in ('base','project','btmiss'):
            b,p,m,u,w=aggreg(pairs,v)
            lines+=[f'| {title} | {v} | {b} | {f(p)} | {f(m)} | {f(u)} | {f(w)} |']
    lines+=['','## Изменения относительно двух контролей','',
        'По запросам считаются выигрыши, равенства и проигрыши по B. В столбце G каждая загрузка имеет вес один. '
        'Для неё берётся средний логарифм B(btmiss)/B(контроль) по запросам, затем экспонента среднего по загрузкам. '
        'Ниже единицы означает меньше работы. Интервал — 2,5-й и 97,5-й процентили по 5000 повторным выборкам целых загрузок с возвращением, seed 1228. '
        'Звёздочка означает меньше 20 загрузок или меньше пяти загрузок с изменениями. '
        'При отсутствии различий вырожденный интервал не исключает эффект на других данных.','',
        '| Выборка | Контроль | Загрузки | Лучше / равно / хуже | G | 95% | max к контролю |',
        '|---|---|---:|---:|---:|---:|---:|']
    for title,pairs in exact:
        for ref in ('base','project'):
            rows,wl=compare(pairs,ref)
            g,l,h=bootstrap([mean(a)for a in rows.values()])
            mark='*'if len(rows)<20 or sum(any(a)for a in rows.values())<5 else ''
            peak=max(z['btmiss']['b']/z[ref]['b']for _,_,z in pairs)
            lines+=[f"| {title} | {ref} | {len(rows)} | {' / '.join(map(str,wl))} | {f(g,4)} | {f(l,4)}–{f(h,4)}{mark} | {f(peak)} |"]
    lines+=['','## По формам запросов','',
          '| Форма и режим | Запросы | B base | B project | B btmiss | Лучше / равно / хуже к base | К project |',
          '|---|---:|---:|---:|---:|---:|---:|']
    for name,pairs in sorted(groups.items()):
        text=[str(aggreg(pairs,v)[0])for v in ('base','project','btmiss')]
        text+=[' / '.join(map(str,compare(pairs,v)[1]))for v in ('base','project')]
        lines+=[f"| {name} | {len(pairs)} | {' | '.join(text)} |"]
    lines+=['','## Крайние наблюдения','']
    for ref in ('base','project'):
        for up,label in [(True,'Максимум'),(False,'Минимум')]:
            lines+=[f"- {label} отношения к {ref}. "+explain(witness(allpairs,ref,up),ref)]
    lines+=['','Значения характеризуют генератор лаборатории. Повторные запросы внутри одной загрузки зависимы. '
            'Принудительные альтернативы используют временное удаление конкурирующих индексов. Порядок обхода сборок меняется, но прогрев и конкуренцию за ресурсы исключить нельзя. '
            'Строки о новых конфигурациях отсекают пересечения с поиском по параметрам, а не все структурные сходства.','']
    return '\n'.join(lines)
def save(tests):
    note=ROOT/'notes/holdout-results.md'
    result=produce(tests)
    body=result.replace('](../records/','](../work/next/records/').replace('](../frozen.json)','](../work/next/frozen.json)')
    for k in ('holdout-spec.md','holdout_review.py'):body=body.replace(']('+k+')','](../work/next/notes/'+k+')')
    out=ROOT.parents[1]/'outputs/btcost-holdout.md' if ROOT.parent.name=='work'else ROOT/'btcost-holdout.md'
    for dest,data in [(note,result),(out,body)]:
        tmp=dest.with_name('.'+dest.name+'.'+str(os.getpid()))
        tmp.write_bytes(data.encode());tmp.replace(dest)
if __name__=='__main__':
    tests=load()
    if '--write'in sys.argv:save(tests)
    elif '--verify'in sys.argv:
        assert (ROOT/'notes/holdout-results.md').read_bytes()==produce(tests).encode()
        print('OK paired holdout',len(tests))
    else:
        sys.stdout.reconfigure(encoding='utf-8')
        print(produce(tests))
