"""Проверка конечного горизонта и границ для частичных пометок LP_DEAD.

Запуск из work/next: python -B notes/horizon_theory.py
Только стандартная библиотека. Источник наблюдений — таблицы cold-results.md.
Значения V=100 и I_D в сценариях ниже не являются измерениями.
"""
from collections import defaultdict
from fractions import Fraction as Q
from functools import lru_cache
from itertools import product
from pathlib import Path


H, E, D = range(3)  # удержание, возможно пометить, уже помечено
ACTIONS = ("M", "I", "V")
STATIC, LATE, EARLY = "open", "after M", "after I or M"
NAMES = (STATIC, LATE, EARLY)


def cold_tables():
    """Проверяем только ранее опубликованные агрегаты, без чтения новых серий."""
    text = Path(__file__).with_name("cold-results.md").read_text(encoding="utf-8-sig")
    routes, timing, bitmap = {}, {}, {}
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        row = [s.strip() for s in line.strip("|").split("|")]
        if len(row) == 4 and row[0] in ("Оставлена", "Отпущена") and row[1] in ("M M M", "I M M"):
            key = row[0] == "Отпущена", row[1][0]
            routes[key] = tuple(tuple(map(int, cell.split(", "))) for cell in row[2:4])
        if len(row) == 4 and row[0].isdigit() and "," in row[1] and row[-1].isdigit():
            timing[int(row[0])] = (Q(row[1].replace(",", ".")), Q(row[2].replace(",", ".")), int(row[3]))
        if len(row) == 5 and row[0] in ("До I", "После I с отпущенным горизонтом"):
            bitmap[row[0]] = tuple(int(s.replace(" ", "")) for s in row[1:])
    assert bitmap["До I"] == (4399,49,64,113)
    assert bitmap["После I с отпущенным горизонтом"] == (1,49,1,50)
    for pin_free, start in product((False,True), ("I","M")):
        costs, fetched = routes[pin_free,start]
        if pin_free and start == "I":
            assert (costs,fetched) == ((160,50,50),(4399,1,1))
        else:
            assert (costs,fetched) == ((113,113,113),(4399,4399,4399))
    print("B: горизонт, M/IM после отпускания, M/IM при удержании")
    for n in (1,2,3):
        print(n, [sum(routes[pin,a][0][:n]) for pin in (True,False) for a in ("M","I")])
    assert set(timing) == {1,2,3,4,5,10,21}
    print("мкс: горизонт, медиана M минус медиана IM, выигрыши из 8")
    for n,(m,i,wins) in sorted(timing.items()):
        print(n, float(m-i), wins)
    assert timing[5][0]-timing[5][1] == Q("108.60")
    assert timing[21][0]-timing[21][1] == Q("1435.90")


def point(x):
    return tuple(Q(int(j==x)) for j in (H,E,D))


def initial(p):
    assert 0 <= p <= 1
    return (1-p,p,Q(0))


class Model:
    """Три скрытых состояния. До следующего запроса H может перейти в E.

    Гипотезы: после I в E наступает D, в D эффект сохраняется, V не меняет
    индекс U. Операция выдаёт сигнал только в указанном режиме наблюдения.
    Нулевые добавочные цены подготовки и перехода в этой реализации.
    """

    def __init__(self, v, marked_i, feedback, release=Q(0)):
        assert feedback in NAMES and 0 <= release <= 1
        self.v, self.x, self.feedback, self.release = v, marked_i, feedback, release

    def step(self, state, action):
        price = {"M": (113,113,50), "I": (113,160,self.x), "V": (self.v,)*3}[action][state]
        symbol = None
        if self.feedback == EARLY and action == "I":
            symbol = state == E   # зарегистрировано успешное создание пометок
        if self.feedback != STATIC and action == "M":
            symbol = state == D   # M распознал уже удешевлённую группу
        if state == H:
            dest = initial(self.release)
        else:
            dest = point(D if action == "I" else state)
        return price, symbol, dest

    def qvalue(self, n, belief, action):
        assert n > 0 and sum(belief)==1
        expected = Q(0)
        by_signal = defaultdict(lambda: [Q(0)]*3)
        for state,weight in enumerate(belief):
            if not weight:
                continue
            cost,signal,distribution = self.step(state,action)
            expected += weight*cost
            for target,prob in enumerate(distribution):
                by_signal[signal][target] += weight*prob
        for weights in by_signal.values():
            mass = sum(weights)
            updated = tuple(w/mass for w in weights)
            expected += mass*self.solve(n-1,updated)[0]
        return expected

    @lru_cache(maxsize=None)
    def solve(self, n, belief):
        if not n:
            return Q(0), ()
        values = {a: self.qvalue(n,belief,a) for a in ACTIONS}
        cost = min(values.values())
        return cost, tuple(a for a in ACTIONS if values[a] == cost)

    def plan(self, actions, belief):
        cost = Q(0)
        for a in actions:
            next_state = [Q(0)]*3
            for s,p in enumerate(belief):
                c,_,dest = self.step(s,a)
                cost += p*c
                for j,q in enumerate(dest):
                    next_state[j] += p*q
            belief = tuple(next_state)
        return cost


def closed(n, p, v, feedback):
    """Формула для release=0, marked_i>=50, исходное распределение по H,E."""
    m, d = min(113,v), min(50,v)
    k = n-1
    if feedback == EARLY:
        cont = k*((1-p)*m+p*d)
    elif feedback == LATE and k:
        cont = min(k*m, (1-p)*(113+(k-1)*m) + p*(50+(k-1)*d))
    else:
        cont = k*min(v,(1-p)*113+p*50)
    return min(n*m, 113+47*p+cont)


def informed(n,p,v):
    """Возможность заранее без затрат отличить H от E при release=0."""
    m,d = min(113,v),min(50,v)
    return (1-p)*n*m + p*min(n*m,160+(n-1)*d)


def observed_pair_voi(n,p,g):
    """Только две исходные последовательности. g уплачивается лишь для IM..."""
    gain = (n-1)*63-47
    return p*max(0,gain-g)-max(0,p*gain-g)


def finite_tests():
    checks = 0
    for v,x in product((5,49,50,51,80,100,112,113,114,200),(50,70,200)):
        for mode in NAMES:
            model = Model(v,x,mode)
            for n,p in product((1,2,3,4,8),[Q(j,7) for j in range(8)]):
                val,_ = model.solve(n,initial(p))
                assert val == closed(n,p,v,mode)
                assert informed(n,p,v) <= val
                if mode == EARLY:
                    upper = min(n*min(113,v),160+(n-1)*min(50,v))
                    exact = (1-p)*model.solve(n,point(H))[0]+p*model.solve(n,point(E))[0]
                    assert exact == informed(n,p,v) == (1-p)*n*min(113,v)+p*upper
                checks += 1
    print("точных сверок Беллмана с формулой",checks)
    for n,p,g in product(range(1,8),[Q(j,8) for j in range(9)],(0,1,5,20,80)):
        m = 113*n
        probe = 160+50*(n-1)+g
        no_info = min(m,(1-p)*(m+g)+p*probe)
        info = (1-p)*m + p*min(m,probe)
        assert observed_pair_voi(n,p,g) == no_info-info >= 0
        if g == 0:
            assert no_info==info
    print("EVPI до запуска, две последовательности, n=3 p=1/4 g=20", observed_pair_voi(3,Q(1,4),20))

def feedback_examples():
    p = Q(1,2)
    print("Синтетический V=100, n=3, p=1/2. Цена и первые оптимальные действия")
    for mode,cost in zip(NAMES,(Q(599,2),293,Q(573,2))):
        model = Model(100,70,mode)
        val, act = model.solve(3,initial(p))
        assert val == cost
        print(mode,val,act)
    assert informed(3,p,100)==280
    print("точный сигнал перед стартом",informed(3,p,100))
    print("выигрыш над M^3:",339-Q(573,2))
    print("сожаление постоянного V при E:",300-260)
    # Состояние H известно заранее, после первого действия удержание снято.
    model = Model(100,70,EARLY,release=Q(1))
    v, act = model.solve(4,point(H))
    assert v == 360 and act == ("V",)
    assert model.plan("VIMM",point(H)) == v
    print("снятие после шага 1", v, "цена первого хода",
          [model.qvalue(4,point(H),a) for a in ACTIONS])
    # При отсутствии обратной связи независимо перебираем все слова длины n.
    checks = 0
    for v,release,x in product((5,100,150), (Q(0),Q(1,3),Q(1)), (50,100)):
        model = Model(v,x,STATIC,release)
        p0 = initial(Q(1,4))
        for n in (1,2,3,4):
            best = min(model.plan(word,p0) for word in product(ACTIONS,repeat=n))
            assert best == model.solve(n,p0)[0]
            checks += 1
    print("сверки с перебором всех последовательностей", checks)
    # На ранних трассах цена второго I в D не определена.
    for x in (50,60):
        model = Model(100,x,EARLY)
        def price(a):
            # Синтетическая добавка за смену метода. Не включена в измеренный B.
            return model.plan(a,point(E)) + 5*sum(u!=v for u,v in zip(a,a[1:]))
        values = {a:price(a) for a in map("".join, product(ACTIONS,repeat=3))}
        routes = [a for a,c in values.items() if c==min(values.values())]
        assert routes == (["III"] if x==50 else ["IMM"])
        print("I в D",x,"варианты III IMM MMM VVV",
              [int(values[a]) for a in ("III","IMM","MMM","VVV")], "минимум",routes)




def preparation_formula(n, p, x, y, v, setup, switch, early):
    """Фиксированная цена при первом использовании, одинаковая цена каждой смены.

    y и x — повторный I в H и D. В раннем режиме ровно первый I раскрывает H/E.
    Стартовых планов нет, общего изменения горизонта или DML тоже нет.
    """
    assert n >= 1 and switch >= 0 and min(setup.values()) >= 0
    k = n-1
    no_i = min(setup["M"]+113*n, setup["V"]+v*n)
    def tail(i,m):
        return min(k*i,k*m+setup["M"]+switch,k*v+setup["V"]+switch)
    follow = ((1-p)*tail(y,113)+p*tail(x,50) if early else
              tail((1-p)*y+p*x,113-63*p))
    try_i = setup["I"]+113+47*p+follow
    return min(no_i,try_i), no_i, try_i


def brute_preparation(n,p,x,y,v,setup,switch,early):
    # Все слова допустимы. Условные планы выбирают разные окончания только
    # если общий префикс уже включает наблюдаемый первый I.
    groups = defaultdict(list)
    for word in map("".join,product(ACTIONS,repeat=n)):
        fees = sum(setup[a] for a in set(word))
        fees += switch*sum(a!=b for a,b in zip(word,word[1:]))
        h = e = fees
        used_i = False
        for action in word:
            if action == "I":
                h += y if used_i else 113
                e += x if used_i else 160
                used_i = True
            elif action == "M":
                h += 113
                e += 50 if used_i else 113
            else:
                h += v
                e += v
        common = word[:word.index("I")+1] if early and used_i else word
        groups[common].append((h,e))
    return min((1-p)*min(h for h,e in costs) + p*min(e for h,e in costs)
               for costs in groups.values())


def preparation_tests():
    checked = 0
    for n,p,(x,y,v),fees,s,early in product(
            (1,2,3,4), (Q(0),Q(1,2),Q(2,7),Q(1)),
            ((60,113,100),(50,113,5),(45,150,180),(250,210,165)),
            ((0,0,0),(30,5,21),(1000,0,0)),(0,5),(False,True)):
        setup = dict(zip(ACTIONS,fees))
        val,_,_ = preparation_formula(n,p,x,y,v,setup,s,early)
        assert val == brute_preparation(n,p,x,y,v,setup,s,early)
        checked += 1
        if not early and setup["M"] <= setup["V"] and n >= 2:
            k = n-1
            base = setup["I"]+113+47*p
            four = min(setup["M"]+113*n, setup["V"]+v*n,
                       base+k*((1-p)*y+p*x), base+k*(113-63*p)+setup["M"]+s)
            assert four == val
    setup = {"I":0, "M":1000, "V":0}
    assert preparation_formula(3,Q(1),250,210,165,setup,0,False) == (490,495,490)
    print("проверки с платой за первое использование и смену",checked)
    for early in (False,True):
        row = preparation_formula(3,Q(1,2),60,113,100,dict.fromkeys(ACTIONS,0),5,early)
        assert row == ((Q(583,2),300,Q(583,2)) if early else (300,300,Q(609,2)))
        print("смена за 5, сигнал после I",early,"минимум / без I / с I",*row)


def interpolate(line,p):
    return line[0]*(1-p) + line[1]*p


def envelope(lines,p):
    return max(interpolate(line,p) for line in lines)


def policy_lines(n,v,release):
    """Точная верхняя огибающая выигрыша над n*min(v,113) до пометки.

    Пара (u,w) означает аффинную функцию (1-p)*u+p*w. Первый ход I
    распознаёт успех, поэтому оптимальное продолжение для каждой его ветви
    можно выбрать сразу. Ход ожидания сохраняет прежнюю огибающую со сдвигом.
    """
    m,d = min(v,113),min(v,50)
    gamma,L = m-d,113-m
    lines = [(Q(0),Q(0))]
    cutoff = None
    for j in range(1,n+1):
        X = j*m-160-(j-1)*d
        wait = [(interpolate(line,release),line[1]) for line in lines]
        try_i = (envelope(lines,release)-L,Q(X))
        if X>0:
            cutoff = Q(0)
            for w in wait:
                a,b = w[0]-try_i[0],try_i[1]-w[1]
                assert b>0
                if a>0:
                    cutoff = max(cutoff,Q(a,a+b))
            low,high = Q(L,L+X),Q(L,L+min(X,gamma))
            assert low <= cutoff <= high
            if release==0:
                assert low==cutoff
            if release==1:
                assert cutoff==high
        lines = wait+[try_i]
    return lines,cutoff


def hazard_tests():
    checks = 0
    for v,hazard in product((5,50,51,80,100,112,113,140),(Q(0),Q(1,5),Q(1,2),Q(1))):
        model=Model(v,70,EARLY,hazard)
        for n in range(1,9):
            lines,t = policy_lines(n,v,hazard)
            probs = {Q(j,9) for j in range(10)}
            if t is not None:
                probs.update((t/2,t,(1+t)/2))
            for p in probs:
                best, actions = model.solve(n,initial(p))
                assert best == n*min(v,113)-envelope(lines,p)
                if t is not None:
                    assert ("I" in actions) == (p>=t)
                checks += 1
    print("проверки огибающей и границ порога",checks)
    for hazard in (Q(0),Q(1,5),Q(1,2),Q(1)):
        lines,t=policy_lines(4,100,hazard)
        model=Model(100,70,EARLY,hazard)
        c,actions=model.solve(4,initial(Q(1,6)))
        print("n=4 V=100 p=1/6, вероятность снятия", hazard, "порог",t,
              "лучшая цена",c,"первые действия",actions)
    # Две ошибки диагностического сигнала с точными априорными вероятностями.
    lines,_ = policy_lines(3,100,Q(0))
    p,sens,spec = Q(1,2),Q(4,5),Q(9,10)
    r = p*sens + (1-p)*(1-spec)
    pos,neg = p*sens/r,p*(1-sens)/(1-r)
    si = r*envelope(lines,pos)+(1-r)*envelope(lines,neg)-envelope(lines,p)
    pi = (1-p)*envelope(lines,Q(0))+p*envelope(lines,Q(1))-envelope(lines,p)
    assert 0<=si<=pi
    print("сигнал: частота +, апостериорные p+,p-, EVSI, EVPI",r,pos,neg,si,pi)


def mask_bounds(b, caps, r):
    """b старых TID на странице ответа, caps на остальных, r не помечено."""
    assert min(caps)>0 and 0<=r<=b+sum(caps)
    count,space = 0,b
    for m in sorted(caps,reverse=True):
        if space >= r:
            break
        count += 1
        space += m
    return count, min(len(caps),r)


def mask_tests():
    checked=0
    for b in range(4):
        for size in (1,2,3,4):
            for caps in product(range(1,4),repeat=size):
                feasible = defaultdict(set)
                for counts in product(*(range(v+1) for v in (b,)+caps)):
                    feasible[sum(counts)].add(sum(v>0 for v in counts[1:]))
                for r, choices in feasible.items():
                    lo,hi = mask_bounds(b,caps,r)
                    assert choices == set(range(lo,hi+1))
                    checked += 1
    print("проверки достижимых чисел heap-страниц",checked)
    # Две допустимые геометрии, демонстрация границ, не реконструкция страниц.
    for b,caps in ((69,[69]*45+[68]*18),(68,[69]*46+[68]*17)):
        assert b+sum(caps)==4398 and len(caps)==63
        assert mask_bounds(b,caps,63)==(0,63)
        assert mask_bounds(b,caps,0)==(0,0)
    print("r=63", "TID",63+1,"пометок",4398-63,"диапазон по двум примерам",50,113)
    for n in (2,3):
        j = max(j for j in range(64) if (63-j)*(n-1)>47)
        assert j == (15 if n==2 else 39)
        print("n",n,"максимальное j для экономии",j)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    cold_tables()
    finite_tests()
    feedback_examples()
    mask_tests()
    preparation_tests()
    hazard_tests()
