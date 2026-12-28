"""Парето и чувствительность фиксированных реализаций. Ничего не записывает.

Из work/next: python -B notes/robust.py [--through t002906]
Для прямого чтения ZIP без запуска кода из него: добавить --archive file.zip.
Один запрос соответствует одной парной строке из holdout_review.usable.
"""
import argparse
import gzip
import hashlib
import json
import sys
import zipfile
from fractions import Fraction as Q
from itertools import combinations
from pathlib import Path

ORDER = ("wide", "hot", "cold")
ALL = ("all", "wide", "versions", "hot", "cold")
ROOT = Path(__file__).resolve().parents[1]


def verify_plan(plan):
    """Тот же B и перечень путей, что в protocol.measure, из сырых планов."""
    def walk(node):
        yield node
        for child in node.get("Plans", []):
            yield from walk(child)
    root = plan["Plan"]
    b = sum(root.get(region+" "+op+" Blocks", 0)
            for region in ("Local","Shared") for op in ("Hit","Read"))
    names = [p["Index Name"] for p in walk(root) if "Index Name" in p]
    assert b > 0 and root["Actual Rows"] == 1
    return b, "+".join(names) or root["Node Type"]


def archive_rows(z):
    """Читаем только данные из архива, без exec/import чужого protocol.py."""
    paths = set(z.namelist())
    roots = [f[:-len("frozen.json")] for f in paths
             if f.endswith("frozen.json") and
             f[:-len("frozen.json")]+"protocol.py" in paths]
    if len(roots) != 1:
        raise ValueError("Expected one directory with frozen.json and protocol.py")
    prefix = roots[0]
    def get(f):
        return z.read(prefix+f)
    frozen = json.loads(get("frozen.json"))
    for name,digest in frozen["protocol"].items():
        assert hashlib.sha256(get(name)).hexdigest() == digest
    for name,digest in frozen["hashes"].items():
        assert hashlib.sha256(get(name+".patch")).hexdigest() == digest
    out = []
    for path in sorted(p for p in paths if p.startswith(prefix+"summaries/t") and p.endswith(".json")):
        r = json.loads(z.read(path))
        if r["kind"] != "blind":
            continue
        data = json.loads(gzip.decompress(get("records/"+r["id"]+".json.gz")))
        assert data["patches"] == r["patches"] and data["order"] == r["order"]
        assert set(data["plans"]) == set(frozen["versions"])
        for v,plans in data["plans"].items():
            assert set(q for q in plans if "_force_" not in q) == set(r["scores"])
            for q,row in r["scores"].items():
                a = row[v]
                assert verify_plan(plans[q]) == (a["b"],a["path"])
                forced = {}
                count = 0
                for name,plan in plans.items():
                    if name.startswith(q+"_force_"):
                        count += 1
                        key = name.split("_force_",1)[1]
                        b,path_name = verify_plan(plan)
                        expected = {"u":"acct_u","ver":"acct_ver"}.get(key,key)
                        if path_name == expected:
                            forced[key] = b
                valid = len(forced)==count and any(
                    {"u":"acct_u","ver":"acct_ver"}.get(k,k) != a["path"] for k in forced)
                assert a["forced"] == forced and a["valid"] == valid
        out.append(r)
    return frozen,out


def source(archive=None):
    if archive:
        with zipfile.ZipFile(archive) as z:
            return archive_rows(z)
    sys.path.insert(0,str(ROOT/"notes"))
    import holdout_review
    frozen = json.loads((ROOT/"frozen.json").read_bytes())
    return frozen,holdout_review.load()


def paired(frozen,tests):
    versions = tuple(frozen["versions"])
    assert len(set(versions))==8 and frozen["target"]=="btmiss"
    rows,excluded = [],[]
    for t in tests:
        assert t["kind"]=="blind" and t["focus"]==frozen["target"]
        assert sorted(t["order"])==sorted(versions)
        assert t["patches"]==dict(base="9a96fa1fb5bb",**frozen["hashes"])
        family = t["params"]["family"]
        assert set(t["scores"]) == ({"full","prefix","any1"} if family=="wide" else {"hot","cold"})
        for q,z in t["scores"].items():
            assert set(z) == set(versions)
            bad = [v for v in versions if not z[v]["valid"]]
            if bad:
                excluded.append((t["id"],q,bad))
                continue
            b = {v:z[v]["b"] for v in versions}
            best = {v:min(b[v], *z[v]["forced"].values()) for v in versions}
            assert all(best[v] == z[v]["best"] and best[v]>0 for v in versions)
            rows.append(dict(id=t["id"],q=q,group="wide" if family=="wide" else q,
                             b=b,best=best,common=min(best.values()),free=min(b.values())))
    return versions,rows,excluded


def selected(rows,group):
    return [r for r in rows if group in ("all",r["group"]) or
            (group=="versions" and r["group"] in ("hot","cold"))]


def risk(row,v,denom):
    if denom == "own":
        d = row["best"][v]
    elif denom == "base":
        d = row["b"]["base"]
    else:
        d = row[denom]
    return Q(row["b"][v],d)


def stats(rows,v,denom):
    vals = sorted(risk(r,v,denom) for r in rows)
    return (sum(r["b"][v] for r in rows),vals[(95*len(vals)-1)//100],vals[-1])


def dominates(u,v):
    assert len(u)==len(v)
    return u != v and all(x<=y for x,y in zip(u,v))


def frontier(scores):
    return [v for v,b in scores.items() if not any(dominates(a,b) for a in scores.values())]


def dot(u,v):
    return sum(a*b for a,b in zip(u,v))


def minus(u,v):
    return tuple(a-b for a,b in zip(u,v))


def cross(u,v):
    a,b,c=u
    x,y,z=v
    return (b*z-c*y,c*x-a*z,a*y-b*x)


def vertices(scores,v):
    """Все вершины области, где v не хуже остальных, в координатах W,H,C."""
    constraints = [(1,0,0),(0,1,0),(0,0,1)]
    constraints += [minus(s,scores[v]) for s in scores.values() if s!=scores[v]]
    points=set()
    for a,b in combinations(constraints,2):
        p=cross(a,b)
        if not sum(p):
            continue
        w=tuple(Q(x,sum(p)) for x in p)
        if all(dot(w,c)>=0 for c in constraints):
            assert sum(w)==1 and min(w)>=0 and dot(w,scores[v])==min(dot(w,s) for s in scores.values())
            points.add(w)
    return tuple(sorted(points))


def regions(scores):
    """Области могут вырождаться в отрезки и отдельные точки при ничьих."""
    areas={v:vertices(scores,v) for v in scores}
    for i in range(3):
        pure=tuple(Q(i==j) for j in range(3))
        assert {v for v,s in scores.items() if s[i]==min(x[i] for x in scores.values())} == {
            v for v,p in areas.items() if pure in p}
    return areas


def mixtures(rows,versions,key):
    class_rows = [selected(rows,k) for k in ORDER]
    def price(r,v):
        return Q(r["b"][v]) if key=="B" else risk(r,v,key)
    return {v:tuple(sum(price(r,v) for r in group)/len(group)
                    for group in class_rows) for v in versions}


def edges(scores,u,v):
    """Два порога попарного равенства при W=0 и H=0. Вне [0,1] нет смены."""
    W,H,C = minus(scores[u],scores[v])
    def at(x):
        if x==C:
            return "all" if x==0 else "none"
        z=C/(C-x)
        return fmt(z) if 0<=z<=1 else "none"
    return at(H),at(W)


def fmt(x):
    return f"{x} ({float(x):.8f})"


def version_switch(rows,tests):
    """Цена btmiss минус base в паре на versions и чувствительность к удалению загрузки."""
    meta={t["id"]:t["params"] for t in tests}
    pairs={}
    for r in selected(rows,"versions"):
        pairs.setdefault(r["id"],{})[r["q"]]=r["b"]["btmiss"]-r["b"]["base"]
    print("\nversions, btmiss минус base. Чувствительность на полных парах одной загрузки")
    print("частичные пары пропущены только здесь",sum(len(p)!=2 for p in pairs.values()))
    def cut(cold,hot):
        if hot==cold:
            return None
        p=Q(cold,cold-hot)
        return p if 0<=p<=1 else None
    for field,val in [(None,None),("mode","generic"),("mode","custom"),
                      ("horizon","held"),("horizon","clean"),("horizon","dirty")]:
        d={k:p for k,p in pairs.items() if len(p)==2 and
           (field is None or meta[k][field]==val)}
        if not d:
            continue
        c=sum(p["cold"] for p in d.values())
        h=sum(p["hot"] for p in d.values())
        p=cut(c,h)
        out=[(cut(c-x["cold"],h-x["hot"]),k) for k,x in d.items()]
        valid=[x for x in out if x[0] is not None]
        print(val or "все",len(d),"ΔC",c,"ΔH",h,"порог",
              fmt(p) if p is not None else ("равны всюду" if h==c==0 else "нет"),
              "удаление одной загрузки, порогов",len(valid),end="")
        if valid:
            a,b=min(valid),max(valid)
            print(" от",fmt(a[0]),a[1],"до",fmt(b[0]),b[1])
        else:
            print()


def report(tests,frozen):
    vs,rows,excluded=paired(frozen,tests)
    if not rows:
        raise ValueError("No complete blind pairs")
    print("Срез",tests[0]["id"],tests[-1]["id"],tests[-1]["created"],
          "загрузок",len(tests),"запросов",len(rows),"исключения",excluded)
    print("B собственной лучшей альтернативы различается между сборками:",
          sum(len(set(r["best"].values()))>1 for r in rows))
    print("Ни один свободный выбор не достиг общего минимума:",
          sum(r["free"]>r["common"] for r in rows))
    for group in ALL:
        p = selected(rows,group)
        if not p:
            continue
        print("\n",group,len(p),"сумма общих минимумов",sum(r["common"] for r in p),
              "сумма минимумов свободных",sum(r["free"] for r in p))
        own = {v:stats(p,v,"own") for v in vs}
        pooled = {v:stats(p,v,"common") for v in vs}
        base = {v:(pooled[v][0],stats(p,v,"base")[-1]) for v in vs}
        print("вариант B p95_own max_own p95_common max_common max_free max_base")
        for v in vs:
            print(v,*own[v],*pooled[v][1:],stats(p,v,"free")[-1],base[v][1])
        print("Парето по сумме B, p95, максимуму. Собственный / общий",frontier(own),frontier(pooled))
        print("Парето по сумме B и максимальному отношению к base",frontier(base))
    vectors={v:tuple(r["b"][v] for r in rows) for v in vs}
    print("\nПарето по всем запросам одновременно",frontier(vectors))
    for u,v in combinations(vs,2):
        if vectors[u]==vectors[v]:
            print("одинаковые B",u,v)
        for a,b in ((u,v),(v,u)):
            if dominates(vectors[a],vectors[b]):
                diffs=[(r["id"],r["q"],r["b"][a],r["b"][b]) for r in rows if r["b"][a]<r["b"][b]]
                print(a,"доминирует",b,"строгих",len(diffs),"первые",diffs[:5])
    for v in vs:
        for key in ("common","free","base"):
            r=max(rows,key=lambda a:risk(a,v,key))
            print("максимум",v,key,risk(r,v,key),r["id"],r["q"],
                  "B",r["b"][v],"свободный минимум",r["free"],"общий",r["common"])
    version_switch(rows,tests)
    if not all(selected(rows,k) for k in ORDER):
        print("Не все три группы заполнены")
        return
    for key in ("B","common"):
        scores = mixtures(rows,vs,key)
        print("\nСреднее",key,"по каждому классу. Парето",frontier(scores))
        den = [min(s[j] for s in scores.values()) for j in range(3)]
        for v,s in scores.items():
            ratio = max(a/b for a,b in zip(s,den))
            diff = max(a-b for a,b in zip(s,den))
            print(v,*map(str,s),"максимум к лучшей из восьми при неизвестной смеси",
                  fmt(ratio),"максимальная разность",fmt(diff))
        delta = minus(scores["btmiss"],scores["base"])
        print("Разности средних btmiss минус base в W H C",*delta)
        print("При W=0 и 4% hot разность",fmt(dot(delta,(0,Q(1,25),Q(24,25)))))
        print("Вершины областей минимума (W,H), C=1-W-H")
        for v,points in regions(scores).items():
            print(v, " ".join(f"({a},{b})" for a,b,c in points) or "нет")
        print("Попарное равенство на осях при W=0 (доля H), при H=0 (доля W)")
        for u,v in (("btmiss","base"),("btmiss","project"),("v2","tail"),
                    ("tail","locality"),("btmiss","tail")):
            print(u,v,*edges(scores,u,v))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through",help="Включительно, например t002906. По умолчанию весь завершённый blind.")
    parser.add_argument("--archive",type=Path,help="ZIP со структурой work/next")
    args = parser.parse_args()
    frozen,tests = source(args.archive)
    if args.through:
        tests = [t for t in tests if t["id"]<=args.through]
        if not tests or tests[-1]["id"]!=args.through:
            parser.error("Нет указанной границы в blind")
    report(tests,frozen)


if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
