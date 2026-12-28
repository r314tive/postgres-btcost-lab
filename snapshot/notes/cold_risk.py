"""Audit only t002626..t002680. No imports from the harness, no server.
Run python -B notes/cold_risk.py from work/next. Prices B are execution buffer counts.
"""
from collections import Counter
from fractions import Fraction as Q
from hashlib import sha256
import gzip
import json
from math import ceil, log2, sqrt
from pathlib import Path
import re

P = Path(__file__).resolve().parents[1]
CUT = range(2626, 2681)
FOCUS = "btmiss"
PATCH = "45e6a929a62adfbff7e23f11a87448490fbf33c57a177754c0e8f42a8bc62e60"


def nodes(root):
    yield root
    for child in root.get("Plans", []):
        yield from nodes(child)


def buffers(root):
    return sum(root[source+" "+mode+" Blocks"]
               for source in ("Shared", "Local") for mode in ("Hit", "Read"))


def action(root):
    seq = [d["Index Name"] for d in nodes(root) if "Index Name" in d]
    return "+".join(seq) if seq else root["Node Type"]


def matrix_check(summary, rec):
    """Match the recorded single-index alternatives after DROP INDEX."""
    q = rec["params"]
    version = q["family"] == "versions"
    assert summary["focus"] == FOCUS and summary["kind"] == "blind"
    assert summary["patches"][FOCUS] == rec["patches"][FOCUS] == PATCH
    assert summary["params"] == q
    assert "SET plan_cache_mode = force_" + q["mode"] + "_plan;" in rec["probe"]
    if version:
        assert set(summary["scores"]) == {"hot","cold"}
        assert rec["pin"] == int(q["horizon"] == "held")
        cases = re.findall(r"^\\echo CASE (.+)$", rec["probe"], re.MULTILINE)
        assert cases == [key + suffix for suffix in ("","_force_u","_force_ver")
                         for key in ("hot","cold")]
        # Shared prepared query, each invocation rerun once into the capture.
        assert rec["probe"].count("PREPARE bt_probe(") == 3
        assert rec["probe"].count("\\g /dev/null") == 6
    else:
        assert q["family"] == "wide" and set(summary["scores"]) == {"full","any1","prefix"}
    for query, scores in summary["scores"].items():
        assert set(scores) == set(rec["plans"])
        for build, saved in scores.items():
            docs = rec["plans"][build]
            root = docs[query]["Plan"]
            assert root["Actual Rows"] == root["Actual Loops"] == 1
            assert action(root) == saved["path"] and buffers(root) == saved["b"]
            assert saved["cost"] == root["Total Cost"] and saved["valid"]
            assert saved["ms"] == docs[query]["Execution Time"]
            assert saved["planning"] == docs[query]["Planning Time"]
            for key, price in saved["forced"].items():
                control = docs[query+"_force_"+key]["Plan"]
                assert control["Actual Rows"] == control["Actual Loops"] == 1
                assert action(control) == ("acct_"+key if version else key)
                assert buffers(control) == price
            assert saved["best"] == min(saved["b"], *saved["forced"].values())
            if not version:
                continue
            assert saved["forced"] == scores[FOCUS]["forced"]
            assert set(saved["forced"]) == {"u","ver"}
            assert saved["best"] == min(saved["forced"].values())
            if saved["path"].startswith("acct_"):
                assert saved["b"] == saved["forced"][saved["path"][5:]]
            else:
                assert saved["path"] == "Seq Scan" and summary["id"] == "t002643"
                assert saved["b"] == 9
            assert saved["path"] == summary["scores"]["hot"][build]["path"]
            for suffix in ("","_force_u","_force_ver"):
                plan = docs[query+suffix]["Plan"]
                alt = docs["hot"+suffix]["Plan"]
                assert (plan["Node Type"],plan["Total Cost"]) == (alt["Node Type"],alt["Total Cost"])
                clauses = " ".join(str(d.get(k, "")) for d in nodes(plan)
                                   for k in ("Index Cond","Recheck Cond","Filter"))
                params = set(re.findall(r"\$[12]",clauses))
                assert params == ({"$1","$2"} if q["mode"]=="generic" else set())


def local_price(rec):
    """Conditional reconstruction of EXPLAIN Total Cost for t002643."""
    q = rec["params"]
    assert (q["n"],q["updates"],q["horizon"],q["mode"],q["include"]) == (78,500,"dirty","custom",True)
    assert rec["block"]==8 and q["rpc"]==4 and not rec["pin"]
    assert "ROLLBACK PREPARED 'bt_hold';\nANALYZE acct;" in rec["setup"]
    hp, u, v = rec["physical"]
    assert (hp["relpages"],hp["relallvisible"],u["relpages"],v["relpages"]) == (9,0,12,4)
    assert all(r["reltuples"]==78 for r in (hp,u,v))
    width = sum(r["avg_width"] for r in rec["stats"])
    n = q["n"]
    density = (8192-24)//(width+24+4)
    packed = ceil(n/density)
    unmarked = hp["relpages"] - hp["relallvisible"]
    pressure = 1 + max(0,unmarked-packed)
    assert (width,density,packed,pressure)==(79,76,2,8)
    leaves = ceil((u["relpages"]-1)*pressure/n)
    rpc = q["rpc"]
    start = .0025*(ceil(log2(n))+100)
    low = start+2*rpc+.0075
    index_high = start+rpc*(leaves+1)+pressure*.0075
    charge = lambda w: sqrt(low*max(index_high,low+w))+.0125
    seq = hp["relpages"] + n*(.01+2*.0025)
    impl = rec["plans"][FOCUS]
    for key in ("cold","hot"):
        assert impl[key]["Plan"]["Total Cost"] == seq
        assert impl[key+"_force_ver"]["Plan"]["Total Cost"] == 12.56
        assert rec["plans"]["base"][key]["Plan"]["Total Cost"] == round(low+.0125,2)
        assert [w for w in range(unmarked+1)
                if round(charge(w),2)==impl[key+"_force_u"]["Plan"]["Total Cost"]] == [7]
        assert all(doc["Plan"]["Shared Read Blocks"] == 0 for doc in impl.values())
    print("cost reconstruction",start,low,index_high,charge(7),seq)
    assert round(charge(7),2)==11.26
    for build in ("base","project",FOCUS):
        print(build, [(key,action(doc["Plan"]),buffers(doc["Plan"]))
                      for key,doc in rec["plans"][build].items() if key in ("cold","hot")])
    print("t002643 (execution,planning), us by action")
    for suf in ("_force_u","_force_ver",""):
        print(suf or "seq", [(round(1000*impl[k+suf]["Execution Time"]),
                               round(1000*impl[k+suf]["Planning Time"])) for k in ("cold","hot")])


def heavy(rec):
    q = rec["params"]
    assert q["mode"]=="generic" and q["horizon"]=="held" and rec["pin"]==1
    assert rec["physical"][0]["bytes"] == 64*8192 and q["updates"]==4398
    assert q["n"] == 51 and rec["block"] == 8
    for build, docs in rec["plans"].items():
        for key in ("cold","hot"):
            for name in ("u","ver"):
                plan = docs[key+"_force_"+name]["Plan"]
                child, = plan["Plans"]
                assert plan["Node Type"] == "Bitmap Heap Scan" and plan["Lossy Heap Blocks"] == 0
                assert child["Node Type"]=="Bitmap Index Scan"
                observed = (child["Actual Rows"],child["Index Searches"],buffers(child),plan["Exact Heap Blocks"])
                expected = ((4399,1,49,64) if key=="hot" else (1,1,2,1)) if name=="u" else (1,2,4,1)
                assert observed == expected and sum(observed[2:]) == buffers(plan)

def pair(s):
    cold, hot = (s["scores"][key][FOCUS]["forced"] for key in ("cold","hot"))
    c,h,v = cold["u"],hot["u"],cold["ver"]
    assert c <= h and v == hot["ver"]
    return c,h,v


def lines(triples):
    # At probability x of U: relative cost intercept + slope*x.
    for c,h,v in triples:
        for u in (c,h):
            yield Q(v,min(v,u)),Q(u-v,min(v,u))


def minimax(triples):
    data = list(lines(triples))
    switches = {Q(0), Q(1)}
    for a,b in data:
        for u,v in data:
            if b!=v and 0 <= (u-a)/(b-v) <= 1:
                switches.add((u-a)/(b-v))
    def score(p):
        return max(a+b*p for a,b in data)
    risk,q = min((score(p),p) for p in switches)
    return min(score(0),score(1)),risk,q


def game(c,h,v):
    pure, mixed, q = minimax([(c,h,v)])
    if c < v < h:
        p = Q(v-c,h-c)
        u,w = Q(h-v,v),Q(v-c,c)
        assert pure == 1+min(u,w) and mixed == 1+u*w/(u+w) and q == w/(u+w)
        assert c + (h-c)*p == v
        assert Q(v,1)/(c+(v-c)*p) == mixed
        value = p*(h-v)
        assert value == (1-p)*(v-c)
    else:
        p = None
        value = Q(0)
        assert pure == mixed == 1
    assert value < 2
    return p,pure,mixed,q,value


def aggregate(triples):
    # Equal weight for each table. Nature chooses a single hot fraction
    # for the whole panel, with no correlation between heat and table.
    O0 = sum(min(c,v) for c,h,v in triples)
    O1 = sum(min(h,v) for c,h,v in triples)
    points = {Q(0),Q(1)} | {Q(v-c,h-c) for c,h,v in triples if c<v<h}
    def bound(p):
        return sum(min(v,c+(h-c)*p) for c,h,v in triples)/(O0+(O1-O0)*p)
    r,p = max((bound(p),p) for p in points)
    # Choose the least costly average action at p, breaking ties towards V.
    c0,c1,d0,d1 = 0,0,0,0
    feasible = {(0,0)}
    for c,h,v in triples:
        if c+(h-c)*p < v:
            c0+=c
            c1+=h
        else:
            c0+=v
            c1+=v
        if c+(h-c)*p == v:
            d0+=v-c
            d1+=h-v
        # Exact set of totals from undominated local choices, allowing independent
        # actions across tables. Dominated paths cannot improve either sum.
        opts = {(c,h),(v,v)} if c<v<h else {(min(c,v),min(h,v))}
        feasible = {(x+a,y+b) for x,y in feasible for a,b in opts}
    q = (c0-r*O0)/d0
    assert 0<=q<=1 and (c1+d1*q)/O1 == (c0-d0*q)/O0 == r
    det = min((max(Q(x,O0),Q(y,O1)),x,y) for x,y in feasible)
    print("equal tables, common hot fraction", len(triples), "oracle", O0,O1, "pure", det,
          "random",r,"witness p",p,"tie q(U)",q,"V on ties",c0,c1)


def report(panel):
    triples=[pair(s) for s in panel]
    outcomes=[game(*t) for t in triples]
    oracle=sum(min(c,v)+min(h,v) for c,h,v in triples)
    same=sum(min(c+h,2*v) for c,h,v in triples)
    print("pairs",len(panel),"oracle",oracle,"same",same,"max pair minimax",
          max(r[1] for r in outcomes),max(r[2] for r in outcomes),
          "max value",max(r[4] for r in outcomes))
    print("one label for all",minimax(triples))
    csum, hsum, vsum = (sum(x) for x in zip(*triples))
    print("one label totals cold,hot,V,threshold",csum,hsum,vsum,Q(vsum-csum,hsum-csum))
    assert max(r[1] for r in outcomes)==Q(5,3)
    assert max(r[2] for r in outcomes)==Q(275,167)
    rates = {label: [sum(s["scores"][key][label]["b"] for s in panel)
                     for key in ("cold","hot")] for label in ("base", FOCUS)}
    for label, totals in rates.items():
        print(label,"cold/hot",totals)
    c,h = rates["base"]
    a,b = rates[FOCUS]
    print("btmiss vs base expected sum threshold", Q(a-c,h-c+a-b))
    assert a == b
    aggregate(triples)
    return oracle,same


def main():
    assert sha256((P/"btmiss.patch").read_bytes()).hexdigest() == PATCH
    panel = []
    totals = Counter()
    plans = 0
    for i in CUT:
        tag = f"t{i:06d}"
        s = json.loads((P/"summaries"/(tag+".json")).read_bytes())
        with gzip.open(P/"records"/(tag+".json.gz")) as f:
            rec = json.load(f)
        assert s["id"] == tag
        matrix_check(s,rec)
        f = rec["params"]["family"]
        totals[f,"tables"] += 1
        for sc in s["scores"].values():
            totals[f,"queries"] += 1
            for key in ("best","b"):
                totals[f,key] += sc[FOCUS][key]
        if f == "versions":
            panel.append(s)
            plans += sum(len(docs) for docs in rec["plans"].values())
            if i==2643:
                local_price(rec)
            if i==2654:
                heavy(rec)
    print("input",totals,"version plans",plans)
    assert (len(panel),plans) == (19,912)
    for s in panel:
        c,h,v = pair(s)
        print(s["id"],s["params"]["mode"],s["params"]["horizon"],c,h,v,
              *(str(x) for x in game(c,h,v)))
    both, shared = report(panel)
    generic, generic_shared = report([s for s in panel if s["params"]["mode"]=="generic"])
    assert (both,shared,generic,generic_shared)==(146,168,59,66)
    wide = totals["wide","best"]
    best = both+wide
    only_g = best+generic_shared-generic
    fixed = shared+wide
    observed = totals["wide","b"] + totals["versions","b"]
    assert (best,only_g,fixed,observed) == (1045,1052,1067,1084)
    print("sum fixed slice",best,only_g,fixed,observed)
    generic_cost = sum(s["scores"][key][FOCUS]["b"] for s in panel if s["params"]["mode"]=="generic"
                       for key in ("cold","hot"))
    assert generic_cost == generic_shared
    for s in panel:
        c,h,v = pair(s)
        extra = sum(s["scores"][key][FOCUS]["b"] for key in ("cold","hot")) - min(c+h,2*v)
        assert extra == (8 if s["id"]=="t002643" else 0)
    print("unrecovered probe fee 1, t002654, limits",
          (Q(5,3)*5-5-1)/108,(Q(5,3)*3-3-1)/2)
    assert (Q(5,3)*5-5-1)/108 == Q(7,324)


if __name__ == "__main__":
    main()
