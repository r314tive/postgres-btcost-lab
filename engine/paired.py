"""Offline 5 x 2 x 2 PostgreSQL plan audit. Standard library only, Python 3.9+.

Use analyze(iterable_of_rows), then render(result). B pairs always mean (cold, hot).
The reference below records outcomes, not assumed identities of new binaries.
"""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction as F
import json
from pathlib import Path
import sys
from typing import NamedTuple

# Original 8 KiB released-analyze records. All four builds had the same
# forced U and V controls. U was the free path except for these overrides.
# Tuple fields: U cold, U hot, V cold, V hot, free path overrides.
REFERENCE = {
    "t002643": (3, 8, 5, 5, {"project": "S"}),
    "t002808": (3, 3, 5, 5, {"project": "V"}),
    "t002827": (4, 4, 5, 5, {"project": "V"}),
    "t002844": (3, 3, 5, 5, {"project": "V"}),
    "t002854": (4, 304, 5, 5, {"base": "V", "tail": "V", "project": "V"}),
}
CASES = tuple(REFERENCE)
GUARD = CASES[-1]
BUILDS = ("base", "v2", "tail", "project")
PA, PV, RA, RV = ARMS = ("pinned-analyze", "pinned-vacuum", "released-analyze", "released-vacuum")
SHORT = dict(zip(ARMS, ("PA", "PV", "RA", "RV")))
KEYS = ("cold", "hot")
QUERIES = tuple(k + s for s in ("", "_force_u", "_force_ver") for k in KEYS)
METRICS = ("project-v2", "project-base", "project-tail")
COUNTERS = tuple(f"{s} {op} Blocks" for s in ("Shared", "Local") for op in ("Hit", "Read"))


class Measure(NamedTuple):
    b: int
    shape: str


def reference(case, build, query):
    uc, uh, vc, vh, overrides = REFERENCE[case]
    path = (overrides.get(build, "U") if query in KEYS else
            "U" if query.endswith("_force_u") else "V")
    b = {"U": (uc, uh), "V": (vc, vh), "S": (9, 9)}[path][query.startswith("hot")]
    return Measure(b, ("B" if case == GUARD else "") + path)


def require(ok, label):
    if not ok:
        raise ValueError(label)


def _tree(node):
    """Include child paths in shape. Never sum their buffer counters."""
    require(isinstance(node, dict) and isinstance(node.get("Node Type"), str), "missing Node Type")
    require(node.get("Index Name") is None or isinstance(node["Index Name"], str), "invalid index name")
    children = node.get("Plans", [])
    require(isinstance(children, list), "invalid Plans")
    return (node["Node Type"], node.get("Index Name"), tuple(_tree(c) for c in children))


SHAPES = {("Seq Scan", None, ()): "S"}
for _index, _path in (("acct_u", "U"), ("acct_ver", "V")):
    SHAPES["Index Scan", _index, ()] = _path
    SHAPES["Index Only Scan", _index, ()] = "O" + _path
    SHAPES["Bitmap Heap Scan", None, (("Bitmap Index Scan", _index, ()),)] = "B" + _path


def measure(doc):
    if isinstance(doc, list) and len(doc) == 1:
        doc = doc[0]
    require(isinstance(doc, dict) and isinstance(doc.get("Plan"), dict), "missing Plan")
    root = doc["Plan"]
    for field in ("Actual Rows", "Actual Loops"):
        require(type(root.get(field)) in (int, float) and root[field] == 1, field + " must be 1")
    counts = [root.get(k, 0) for k in COUNTERS]
    require(all(type(n) is int and n >= 0 for n in counts) and sum(counts) > 0, "invalid root buffers")
    shape = _tree(root)
    return Measure(sum(counts), SHAPES.get(shape, repr(shape)))


def _decode(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key " + key)
        result[key] = value
    return result


def read_jsonl(path):
    with Path(path).open(encoding="utf-8-sig") as src:
        for i, line in enumerate(src, 1):
            if line.strip():
                try:
                    yield json.loads(line, object_pairs_hook=_decode)
                except ValueError as exc:
                    raise ValueError(f"{path}:{i} {exc}") from exc


def subtract(a, b):
    return a[0] - b[0], a[1] - b[1]


def mean(values):
    values = list(values)
    require(values, "no pairs")
    return tuple(F(sum(col), len(col)) for col in zip(*values))


def crossing(pair):
    """Hot fraction for a tie, including endpoints. A constant has no unique root."""
    c, h = pair
    if c == h or c*h > 0:
        return None
    return F(c, c-h)


def factorial(arms):
    """Four simple effects followed by release x cleanup difference-in-differences."""
    pa, pv, ra, rv = (arms[k] for k in ARMS)
    a, v = subtract(ra, pa), subtract(rv, pv)
    return a, v, subtract(pv, pa), subtract(rv, ra), subtract(v, a)


def _native(plans):
    return tuple(plans[k].b for k in KEYS)


def _classify(pair):
    c, h = pair
    if c == h == 0:
        return "equal"
    if c > 0 and h > 0:
        return "both_worse"
    if c*h < 0:
        return "trade"
    return "one_worse" if max(pair) > 0 else "better"


def analyze(rows):
    """Index by (case, arm, build, rep). All joins use rep, never file order."""
    data, forced, original, rounds = {}, [], [], set()
    samples = defaultdict(dict)
    controls = defaultdict(dict)
    for i, row in enumerate(rows, 1):
        require(isinstance(row, dict), f"row {i}: not an object")
        c, a, v, r = key = tuple(row.get(k) for k in ("case", "arm", "build", "rep"))
        require(c in CASES and a in ARMS and v in BUILDS and type(r) is int and r >= 0,
                f"row {i}: invalid identifiers {key!r}")
        require(key not in data, f"duplicate row {key}")
        raw = row.get("plans")
        require(isinstance(raw, dict) and set(raw) == set(QUERIES), f"{key}: expected six plans")
        plans = {}
        for query in QUERIES:
            try:
                obs = plans[query] = measure(raw[query])
            except ValueError as exc:
                raise ValueError(f"{key} {query}: {exc}") from exc
            if a == RA:
                want = reference(c, v, query)
                if obs != want:
                    original.append((key, query, want, obs))
        data[key] = plans
        rounds.add(r)
        samples[c, a, v][r] = _native(plans)
        valid = True
        for suffix, path in (("_force_u", "U"), ("_force_ver", "V")):
            for k in KEYS:
                q = k + suffix
                z = plans[q]
                if z.shape not in (path, "B"+path, "O"+path):
                    forced.append((key, q, z))
                    valid = False
                else:
                    controls[c, a, r, q][v] = z
        if valid:
            samples[c, a, "U-V:"+v][r] = tuple(
                plans[k+"_force_u"].b - plans[k+"_force_ver"].b for k in KEYS)
    require(data, "empty input")
    missing, unstable, repeated = [], [], 0
    for c in CASES:
        for a in ARMS:
            for v in BUILDS:
                present = samples[c, a, v]
                missing.extend((c, a, v, r) for r in sorted(rounds - present.keys()))
                if len(present) > 1:
                    repeated += 1
                    for q in QUERIES:
                        obs = {data[c, a, v, r][q] for r in present}
                        if len(obs) > 1:
                            unstable.append(((c, a, v), q, sorted(obs)))
            for other in BUILDS[:-1]:
                p, ref = samples[c, a, "project"], samples[c, a, other]
                for r in sorted(p.keys() & ref.keys()):
                    samples[c, a, "project-"+other][r] = subtract(p[r], ref[r])
    effects = {}
    for c in CASES:
        for metric in (*BUILDS, *METRICS, *("U-V:"+v for v in BUILDS)):
            by_arm = {a: samples[c, a, metric] for a in ARMS}
            common = set.intersection(*(set(xs) for xs in by_arm.values()))
            effects[c, metric] = {r: factorial({a: by_arm[a][r] for a in ARMS}) for r in sorted(common)}
    return dict(data=data, rounds=sorted(rounds), missing=missing, samples=dict(samples),
                effects=effects, original=sorted(original), forced=sorted(forced),
                repeated=repeated, unstable=unstable,
                drift=sorted((k, d) for k, d in controls.items() if len(set(d.values())) > 1))


def _fmt(x):
    return str(x.numerator) if isinstance(x, F) and x.denominator == 1 else str(x)


def _pair(p):
    return " / ".join(f"({_fmt(x)})" if F(x).denominator != 1 else _fmt(x) for x in p) if p is not None else "—"


def _threshold(pair):
    if pair is None:
        return "—"
    c, h = pair
    p = crossing(pair)
    if p is not None:
        return ("p > " if h < c else "p < ") + _fmt(p) if 0 < p < 1 else (
            "p > 0" if h < 0 else "p < 1" if c < 0 else f"нет, = при {_fmt(p)}")
    if c == h == 0:
        return "равны"
    return "любой p" if max(pair) < 0 else "нет"


def _describe(obs):
    return obs.shape.replace("|", "/") + "=" + str(obs.b)


def _short(key):
    c, a, v, r = key
    return f"{c} {SHORT[a]} {v} #{r}"


def _describe_paths(result, case, arm, build, reps):
    rows = result["data"]
    choices = sorted({"/".join(plans[k].shape for k in KEYS)
                      for (c, a, v, r), plans in rows.items()
                      if (c, a, v) == (case, arm, build) and r in reps})
    return ", ".join(choices).replace("|", "/") or "—"


def _priority(result):
    if result["missing"]:
        return f"Сначала завершить матрицу. Первый пропуск — {_short(result['missing'][0])}."
    if result["forced"]:
        key, q, z = result["forced"][0]
        return f"Сначала проверить контроль {_short(key)} {q}, получен {_describe(z)}."
    if result["unstable"]:
        key, q, obs = result["unstable"][0]
        return f"Сначала повторить A/A для {' '.join(key)} {q}. B или путь меняются между повторами."
    if result["original"]:
        key, q, expected, actual = max(result["original"], key=lambda x: abs(x[2].b-x[3].b))
        return (f"Сначала воспроизвести {_short(key)} {q}. В исходнике {_describe(expected)}, "
                f"в измерении {_describe(actual)}. Проверить блок, бинарник, загрузку и порядок прогрева.")
    if result["drift"]:
        c, a, r, q = result["drift"][0][0]
        return f"Сначала сверить физические копии и способ доступа в контроле {c} {SHORT[a]} #{r} {q}."
    first = ("Сначала сделать независимую загрузку A/A с тем же бинарником. "
             if not result["repeated"] else "")
    items = [(sum(d), c, a, r, d) for (c, a, m), by_rep in result["samples"].items()
             if m == "project-v2" for r, d in by_rep.items() if min(d) > 0]
    if items:
        _, c, a, r, d = max(items)
        return first + (f"Проверить {c} {SHORT[a]} #{r}. Здесь максимальна сумма двух одновременных "
                f"проигрышей project относительно v2 ({_pair(d)}). Сверить U−V, число листьев, "
                "LP_DEAD и блоки heap на отдельной копии. Сохранить дешёвый hot на t002854 RA.")
    return first + "Двойных проигрышей project относительно v2 нет. Проверить сохранность выигрыша hot на t002854 RA."


def _source_report(out, result):
    total = sum(k[1] == RA for k in result["data"]) * len(QUERIES)
    diff = result["original"]
    out.extend(["## Воспроизведение исходного released-analyze", "",
                f"Совпали B и форма пути у {total-len(diff)} из {total} доступных планов. "
                f"Ожидалось {120*len(result['rounds'])}. Форма описывает типы узлов и имена индексов. "
                "Совпадение измерений само по себе не подтверждает идентичность бинарников.", "",
                "| Сборка | Совпало свободных | Совпало принудительных |", "|---|---:|---:|"])
    for v in BUILDS:
        n = sum(key[1:3] == (RA, v) for key in result["data"])
        g = Counter(q in KEYS for key, q, _, _ in diff if key[2] == v)
        out.append(f"| {v} | {2*n-g[True]} из {2*n} | {4*n-g[False]} из {4*n} |")
    out.append("")
    if diff:
        for key, q, expected, actual in sorted(diff, key=lambda x: -abs(x[2].b-x[3].b))[:8]:
            out.append(f"- {_short(key)} {q} · ожидалось {_describe(expected)}, получено {_describe(actual)}")
        out.append("")


def _diagnostics(out, result):
    out.extend(["## Повторяемость и контроли", "",
                f"Сочетаний сценария и сборки с повторными измерениями — {result['repeated']}. "
                f"Запросов с расхождением B или формы плана внутри таких сочетаний — {len(result['unstable'])}. "
                "Для A/A требуется подтверждение независимости загрузок и одинакового бинарника.", "",
                f"Принудительных планов без ожидаемого пути — {len(result['forced'])}. "
                "Такие строки исключены из U−V. Свободные пути сохранены. "
                f"Расхождений B или пути между сборками для одного принудительного запроса — {len(result['drift'])}. "
                "Удаление индекса может поменять способ доступа.", ""])
    for key, q, obs in result["unstable"][:4]:
        out.append(f"- {' '.join(key)} {q} · {', '.join(map(_describe, obs))}")
    for key, q, obs in result["forced"][:4]:
        out.append(f"- {_short(key)} {q} · {_describe(obs)}")
    for (c, a, r, q), by_v in result["drift"][:4]:
        desc = ", ".join(f"{v} {_describe(x)}" for v, x in sorted(by_v.items()))
        out.append(f"- {c} {SHORT[a]} #{r} {q} · {desc}")
    out.append("")


def _regressions(out, result):
    samples = result["samples"]
    out.extend(["## Проигрыши project", "",
                "Единица счёта — сценарий и повтор с обеими сборками. Больше B означает проигрыш. "
                "В столбце выигрышей учтены улучшения одного или двух ключей без ухудшения второго.", "",
                "| Относительно | Пар | Хуже оба | Хуже один, второй равен | Обмен | Равны | Выигрыш |",
                "|---|---:|---:|---:|---:|---:|---:|"])
    for m in METRICS:
        counts = Counter(_classify(p) for c in CASES for a in ARMS for p in samples[c, a, m].values())
        out.append(f"| {m[8:]} | {sum(counts.values())} | {counts['both_worse']} | "
                   f"{counts['one_worse']} | {counts['trade']} | {counts['equal']} | {counts['better']} |")
    out.extend(["", "PA и PV удерживают старую транзакцию, RA и RV завершают её до обслуживания. "
                "A означает ANALYZE. V в обозначении сценария означает VACUUM с очисткой индекса и ANALYZE. "
                "В путях U — acct_u, V — acct_ver, S — Seq Scan, B перед именем — bitmap, O — index only.", "",
                "Для каждого сценария усреднены только совпадающие rep. Δ = project − v2. "
                "U−V — разность принудительных путей на project по тем же rep, если все они подтверждены. "
                "В последнем столбце указана доля hot p, при которой среднее B у project строго меньше. "
                "При изменении знака между повторами ориентируйтесь также на диапазон ниже.", "",
                "| Случай | Режим | Пар | v2 | project | Пути v2 → project | Δ | U−V | Хуже оба | project выгоднее |",
                "|---|---|---:|---:|---:|---|---:|---:|---:|---|"])
    for c in CASES:
        for a in ARMS:
            diff = samples[c, a, "project-v2"]
            if not diff:
                out.append(f"| {c} | {SHORT[a]} | 0 | — | — | — | — | — | — | — |")
                continue
            left, right = (mean(samples[c, a, v][r] for r in diff) for v in ("v2", "project"))
            delta = mean(diff.values())
            ctrl = samples[c, a, "U-V:project"]
            spread = mean(ctrl[r] for r in diff) if diff.keys() <= ctrl.keys() else None
            paths = " → ".join(_describe_paths(result, c, a, v, diff) for v in ("v2", "project"))
            losses = sum(min(pair) > 0 for pair in diff.values())
            out.append(f"| {c} | {SHORT[a]} | {len(diff)} | {_pair(left)} | {_pair(right)} | "
                       f"{paths} | {_pair(delta)} | {_pair(spread)} | {losses} | {_threshold(delta)} |")
    out.append("")
    for c in CASES:
        for a in ARMS:
            values = list(samples[c, a, "project-v2"].values())
            if len(set(values)) > 1:
                out.append(f"- {c} {SHORT[a]} · диапазон Δ по координатам от "
                           f"{_pair(tuple(map(min, zip(*values))))} до {_pair(tuple(map(max, zip(*values))))}")
    out.append("")


def _factor_report(out, result):
    out.extend(["## Влияние освобождения транзакции и обслуживания", "",
                "Y берётся отдельно для каждого повтора. Δ оценивает разность свободных планов project − v2. "
                "U−V сравнивает два принудительных пути на project. В таблице приведены средние парные "
                "разности по полным четвёркам одного случая и rep. Последний столбец равен (RV−PV)−(RA−PA). "
                "Он показывает, насколько VACUUM меняет эффект освобождения транзакции.", "",
                "| Случай | Y | Четвёрок | RA−PA | RV−PV | PV−PA | RV−RA | Взаимодействие |",
                "|---|---|---:|---:|---:|---:|---:|---:|"])
    for c in CASES:
        for m, label in (("project-v2", "Δ"), ("U-V:project", "U−V")):
            matched = result["effects"][c, m]
            avg = [mean(values) for values in zip(*matched.values())] if matched else [None]*5
            out.append(f"| {c} | {label} | {len(matched)} | " + " | ".join(map(_pair, avg)) + " |")
    out.extend(["", "Эти разности описывают весь протокол, в том числе прогрев. "
                "Число обращений исполнителя не измеряет длительность или количество различных страниц.", ""])


def _sensitivity(out, result):
    samples = result["samples"]
    out.extend(["## Устойчивость к составу нагрузки", "",
                "Для p от 0 до 1 ожидаемая разность равна (1−p)·Δcold + p·Δhot. "
                "Здесь у случаев одинаковые веса и общая доля hot. "
                "В каждой строке используются только повторы, доступные для всех пяти случаев. "
                "Это диагностическая выборка после отбора исходных проигрышей.", "",
                "| Режим | Повторов | Все пять, Δ | project выгоднее | Без t002854, Δ | project выгоднее |",
                "|---|---:|---:|---|---:|---|"])
    for a in ARMS:
        by_case = {c: samples[c, a, "project-v2"] for c in CASES}
        common = set.intersection(*(set(xs) for xs in by_case.values()))
        if not common:
            out.append(f"| {SHORT[a]} | 0 | — | — | — | — |")
            continue
        all_five, rest = (mean(by_case[c][r] for c in group for r in common)
                          for group in (CASES, CASES[:-1]))
        out.append(f"| {SHORT[a]} | {len(common)} | {_pair(all_five)} | {_threshold(all_five)} | "
                   f"{_pair(rest)} | {_threshold(rest)} |")
    out.append("")
    risk = samples[GUARD, RA, "project-v2"]
    if risk:
        d = mean(risk.values())
        out.extend([f"Отдельно t002854 RA даёт Δ {_pair(d)}. Для project условие строгого выигрыша "
                    f"— {_threshold(d)}. Исходная контрольная граница — 1/300.", ""])



def gate(result, candidate):
    """Diagnostic B gate only. Apply to a full common set of repeats."""
    require(candidate in BUILDS[:-1], "expected base, v2 or tail")
    if result["missing"]:
        return None
    samples = result["samples"]
    reps = result["rounds"]
    fixed = []
    for c in CASES[:-1]:
        double = samples[c, RA, "project-v2"]
        delta = samples[c, RA, "project-"+candidate]
        if all(min(double[r]) > 0 and min(delta[r]) >= 0 and max(delta[r]) > 0 for r in reps):
            fixed.append(c)
    worse = sum(x < 0 for c in CASES for a in ARMS
                for d in samples[c, a, "project-"+candidate].values() for x in d)
    protected = [result["data"][GUARD, RA, candidate, r]["hot"] for r in reps]
    kept = all(z.b <= 5 and z.shape in ("V", "BV", "OV") for z in protected)
    return dict(fixed=fixed, worse=worse, kept=kept, passed=bool(fixed) and not worse and kept)


def _gate_report(out, result):
    out.extend(["## Проверка альтернатив относительно project", "",
                "На каждом повторе хотя бы одного из первых четырёх случаев RA требуем "
                "двойной проигрыш project против v2 и улучшение хотя бы одного ключа альтернативой. "
                "Ухудшения относительно project запрещены на обоих ключах во всех 20 сценариях. "
                "Для hot в t002854 RA дополнительно проверен путь через acct_ver с B ≤ 5.", ""])
    if result["missing"]:
        out.extend(["Проверка отложена до получения полной матрицы.", ""])
        return
    out.extend(["| Сборка | Исправлено случаев RA | Ухудшений на ключ × повтор × сценарий | t002854 сохранён | Условие по B |",
                "|---|---:|---:|---|---|"])
    for build in BUILDS[:-1]:
        g = gate(result, build)
        out.append(f"| {build} | {len(g['fixed'])} | {g['worse']} | "
                   f"{'да' if g['kept'] else 'нет'} | {'да' if g['passed'] else 'нет'} |")
    out.extend(["", "Оценка относится к наблюдаемым свободным планам. Перед сменой формулы проверить "
                "фактический горизонт, правильность ответа, порядок загрузок, планирование и клиентское "
                "время отдельно. Нужна независимая отложенная серия.", ""])

def render(result):
    n = len(result["data"])
    out = ["# PostgreSQL · 20 сценариев с двумя ключами", "",
           f"Загружено {n} из {n+len(result['missing'])} возможных строк при всех наблюдаемых номерах повторов. "
           f"Проверено {n*6} планов. Все пары ниже имеют порядок **cold / hot**. "
           "B — сумма Shared и Local Hit и Read у корня EXPLAIN. "
           "Каждый корень сообщил ровно одну строку за один цикл. Содержание строки по EXPLAIN проверить нельзя.",
           "", "**Что проверить первым**", "", _priority(result), ""]
    _source_report(out, result)
    _diagnostics(out, result)
    _regressions(out, result)
    _factor_report(out, result)
    _sensitivity(out, result)
    _gate_report(out, result)
    return "\n".join(out).replace("\n\n\n", "\n\n")


def main(argv=None):
    cli = argparse.ArgumentParser(description="Paired audit of PostgreSQL 2 x 2 runs")
    cli.add_argument("file", type=Path)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.out is not None:
            require(args.file.resolve() != args.out.resolve(), "input and output must differ")
        report = render(analyze(read_jsonl(args.file)))
        if args.out is None:
            sys.stdout.buffer.write(report.encode("utf-8"))
        else:
            args.out.write_bytes(report.encode("utf-8"))
    except (ValueError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
