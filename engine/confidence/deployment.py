"""Conditional minimax choice of one binary for the whole measured traffic mix."""
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path
import json
from bounds import W, SCALE, fixed, counts, units
from evidence import require
from allocperf import BUILDS, MODES
from weights import read
from phases import save
FEE={'native':0,'kpool':0,'kcache':1,'kplus':1}

def matrix(values,names,pct,grid=W):
    # For every ordered pair retain a witness of the largest additive time loss.
    n=len(names)
    d={}
    for b in BUILDS:
        for a in BUILDS:
            points=[[(w,values[c,w,b],values[c,w,a]) for w in grid] for c in names]
            score,x,y,p=fixed(points,n*pct,(1,1),True)
            require(score==x-y and len(p)==n and sum(p)==n*pct,(a,b,p))
            require(score==sum(values[c,w,b]-values[c,w,a] for c,w in zip(names,p)),p)
            d[b,a]=(F(score,SCALE*n),FEE[b]-FEE[a],p)
    return d,counts(points)[pct*n]

def choice(mat,cost):
    losses={}
    for b in BUILDS:
        losses[b]=max((x+s*cost,a) for (bid,a),(x,s,p) in mat.items() if bid==b)
    best=min(v for v,a in losses.values())
    require(best>=0,'self comparison')
    return tuple(b for b in BUILDS if losses[b][0]==best),losses

def bands(mat):
    # All lines are rational and their slopes are -1, 0 or 1.
    cuts={F(0)}
    for ((x,s,_),(y,t,_)) in combinations(mat.values(),2):
        if s!=t and (y-x)/(s-t)>0:cuts.add((y-x)/(s-t))
    points=sorted(cuts)
    out=[]
    for lo,hi in zip(points,points[1:]+[None]):
        best,_=choice(mat,(lo+hi)/2 if hi is not None else lo+1)
        contact,_=choice(mat,lo)
        # Exact ties at a single point are preserved.
        if out and best==out[-1][2]==contact:
            out[-1]=(out[-1][0],hi,best,out[-1][3])
        else:out.append((lo,hi,best,contact))
    return out

def run(d):
    d=Path(d)
    row=read(d/'kperf.csv')
    fee=F(json.loads((d/'training-cost.json').read_text(),parse_float=F)['total_s'])
    names=sorted({r['case'] for r in row})
    require(len(names)==12,'scenarios')
    table=[]
    proofs=[]
    sections=[]
    for mode in MODES:
        obs={(r['case'],int(r['pct']),r['build']):units(r['tested_us']) for r in row if r['mode']==mode}
        require(len(obs)==len(BUILDS)*len(names)*len(W),'inputs')
        for pct in W:
            mat,total=matrix(obs,names,pct)
            for (b,a),(x,s,p) in mat.items():
                proofs.append(dict(mode=mode,pct=pct,build=b,other=a,intercept=str(x),us=float(x),slope=s,
                        cases=' '.join(names),shares=' '.join(map(str,p))))
            for lo,hi,b,contact in bands(mat):
                sections.append(dict(mode=mode,pct=pct,penalty_from=str(lo),penalty_to='' if hi is None else str(hi),
                       calls_million_above=0 if hi is None else float(fee/hi),
                       calls_million_below='' if lo==0 else float(fee/lo),selected=' '.join(b),
                       ties_at_lower_penalty=' '.join(contact)))
            for million in (10,50,100,1000,0):
                cost=fee/million if million else F(0)
                best,loss=choice(mat,cost)
                const={b:sum(F(obs[c,pct,b],len(names)*SCALE) for c in names)+FEE[b]*cost for b in BUILDS}
                for b in BUILDS:
                    x,s,p=mat[b,'native']
                    worst,opp=loss[b]
                    grid=mat[b,opp][2]
                    def amount(a):return sum(F(obs[c,w,a],len(names)*SCALE) for c,w in zip(names,grid))+FEE[a]*cost
                    require(amount(b)-min(amount(a) for a in BUILDS)==worst,'bad witness')
                    require(const[b]-min(const.values())<=worst,'constant mix')
                    table.append(dict(mode=mode,pct=pct,assignments=total,million=million or 'sunk',fee_us=float(cost),
                        build=b,equal_us=float(const[b]),equal_best=int(const[b]==min(const.values())),
                        max_excess_pg_us=float(x+s*cost),regret_us=float(worst),opponent=opp,chosen=int(b in best),
                        cases=' '.join(names),worst_shares=' '.join(map(str,grid))))
    save(d,'deployment.csv',table)
    save(d,'deployment-pairs.csv',proofs)
    save(d,'deployment-bands.csv',sections)
    return table

if __name__=='__main__':
    import sys
    run(sys.argv[1])


def note(d):
    from costreport import TITLE
    from report import num
    data=read(Path(d)/'deployment.csv')
    changes=read(Path(d)/'deployment-bands.csv')
    lines=['### Какую одну сборку выбрать при неизвестном составе обращений\n']
    add=lines.append
    add('Рассмотрим задачу выбора одной сборки из четырёх на весь срок. Известны протокол, число обращений и общая доля ключа 7. Каждая из 12 историй получает одну и ту же долю трафика. Внутри истории ключ 7 занимает 0, 10, 50 или 100%. За kcache и kplus один раз платим весь интервал обучения и пересчёт таблицы. Стоимость разработки и сборки в эту задачу не входит. Время подготовки соединений исключено, как в kperf.\n')
    add('Для каждого размещения запросов можно задним числом назвать самую быструю из четырёх сборок на весь поток. Переплата — разница времени с этой сборкой в мкс на запрос. Ищем вариант, у которого наибольшая переплата по всем допустимым размещениям минимальна. В последнем столбце показано, при каком количестве запросов этот выбор меняется с kpool на kplus. Точка перехода рассчитана на измеренной сетке, без поправки на шум.\n')
    add('| Режим | Доля 7 | Размещений | При 100 млн | Макс. переплата | Худшая разница к PG | Переход на kplus, млн |')
    add('|---|---:|---:|---|---:|---:|---:|')
    for r in data:
        if r['chosen']!='1' or r['million']!='100':continue
        periods=[p for p in changes if (p['mode'],p['pct'])==(r['mode'],r['pct'])]
        require([p['selected'] for p in periods] == (['kpool'] if r['pct']=='0' else ['kplus','kpool']),periods)
        cutoff=num(float(periods[0]['calls_million_above']),1) if r['pct']!='0' else 'нет'
        add('| '+TITLE[r['mode']]+' | '+r['pct']+'% | '+r['assignments']+' | '+r['build']+' | '+num(float(r['regret_us']),3)+' | '+num(float(r['max_excess_pg_us']),3)+' | '+cutoff+' |')
    add('')
    add('Положительная худшая разница к PG означает, что даже выбранный минимум может проиграть штатной сборке. Пример при 10% ключа 7 в автокоммите показателен. Если локальные доли равны, выбор относительно kpool в среднем проигрывает и при бесплатном обучении. Если известна только общая доля, kplus при очень длинном горизонте уменьшает худшую переплату за упущенный выигрыш. Эти критерии отвечают на разные вопросы. Гарантии отсутствия регрессий такой критерий не даёт.\n')
    add('Полная матрица разностей, размещения с наибольшей переплатой и границы по стоимости даны в deployment-pairs.csv, deployment.csv и deployment-bands.csv. Метод и проверка малым перебором описаны в decision.md. Сравнение предполагает постоянство измеренных затрат внутри истории. В нём нет переобучения, разных весов самих историй или переключения сборок во время работы.\n')
    return '\n'.join(lines)
