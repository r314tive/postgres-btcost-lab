"""Read the frozen t002643 record and check a case-specific PG cost reconstruction.
No server, generated data, curve fitting, or inputs from later trials.
Run with: python3 -B notes/cold_mechanism.py
"""
from hashlib import sha256
from math import ceil, log2, sqrt
from pathlib import Path
import gzip
import json

ROOT = Path(__file__).resolve().parents[1]
TRIAL = "t002643"
RECORD_SHA = "ec5d02670e0b30e37712bf3d7e2f4f6f227226c1964aa8fcb837e2eaf3053d09"
# src/include/optimizer/cost.h, pathnode.c and selfuncs.c at 9a96fa1fb5bb
SEQ, TUP, IDX, OP = 1.0, 0.01, 0.005, 0.0025
FUZZ, PAGE_CPU = 1.01, 50
# Same pressure and interval arithmetic on this case. No sparse-index cap fires.
PRESSURE = ("btmiss", "project", "hedge", "center", "locality")
LABEL = {"acct_u": "U", "acct_ver": "V", "Seq Scan": "S"}


def load():
    raw = (ROOT / "records" / (TRIAL + ".json.gz")).read_bytes()
    assert sha256(raw).hexdigest() == RECORD_SHA
    r = json.loads(gzip.decompress(raw))
    frozen = json.loads((ROOT / "frozen.json").read_bytes())
    assert frozen["target"] == "btmiss"
    assert r["patches"] == dict(base="9a96fa1fb5bb", **frozen["hashes"])
    for filename, digest in frozen["protocol"].items():
        assert sha256((ROOT / filename).read_bytes()).hexdigest() == digest
    for v, digest in frozen["hashes"].items():
        assert sha256((ROOT / (v + ".patch")).read_bytes()).hexdigest() == digest
    assert set(r["plans"]) == set(r["order"]) == set(PRESSURE) | {"base", "v2", "tail"}
    assert r["params"]["mode"] == "custom" and r["pin"] == 0
    assert "CREATE UNIQUE INDEX acct_u ON acct (code) INCLUDE (pad)" in r["setup"]
    assert "CREATE INDEX acct_ver ON acct (tenant, ver)" in r["setup"]
    return r


def pages_fetched(pages, requests):
    """index_pages_fetched(), effective_cache_size share >= pages."""
    return min(pages, ceil(2 * pages * requests / (2 * pages + requests)))


def choose(u, v, seq):
    # This SELECT only. Nonparallel, no useful order or parameters, equal rows.
    # Seq has zero startup. A tie within 1% in total goes to Seq here.
    assert u * FUZZ < v
    return "U" if u * FUZZ < seq else "S"


def costs(r):
    p = r["params"]
    n, rpc = p["n"], p["rpc"]
    phys = {x["relname"]: x for x in r["physical"]}
    col = {x["attname"]: x for x in r["stats"]}
    bs = 1024 * r["block"]
    for x in phys.values():
        assert x["reltuples"] == n and x["relpages"] * bs == x["bytes"]
    h, u, v = (phys[k]["relpages"] for k in ("acct", "acct_u", "acct_ver"))
    assert u <= n + 1 and col["ver"]["n_distinct"] == col["code"]["n_distinct"] == -1
    assert col["tenant"]["n_distinct"] == 1
    # 24 aligned heap header, 4 item identifier, 24 page header, fillfactor 100.
    width = sum(x["avg_width"] for x in col.values()) + 24 + 4
    density = (bs - 24) // width
    packed = ceil(n / density)
    unmarked = h - phys["acct"]["relallvisible"]
    pressure = 1 + max(0, unmarked - packed)
    assert 1 < pressure <= n
    # Hypothesis only: counters admit all non-HOT updates. Test it independently
    # below against every possible discrete heap charge, without fitting a rate.
    work = min(unmarked, ceil(p["updates"] / density))
    print(f"N={n} pages H/U/V={h}/{u}/{v} width={width} density={density} "
          f"packed={packed} unmarked={unmarked} pressure={pressure}")
    # htree=1 for both trees is an assumption checked against reported startup.
    descent = (ceil(log2(n)) + (1 + 1) * PAGE_CPU) * OP
    unit = IDX + OP
    residual = TUP + OP
    assert pages_fetched(h, 1) == ceil(h / n) == 1
    seq = h * SEQ + n * (TUP + 2 * OP)
    assert ceil((u - 1) / n) == 1
    low = descent + rpc + unit + rpc
    normal = low + residual
    leaves = ceil((u - 1) * pressure / n)
    leaf_high = descent + leaves * rpc + pressure * unit + rpc

    def interval(w):
        high = max(leaf_high, low + w * SEQ)
        # One heap fetch is inside low/high. Subtraction and re-addition cancel.
        return sqrt(low) * sqrt(high) + residual

    stressed = interval(work)
    k = col["tenant"]["n_distinct"] + 1
    assert k <= v
    k = min(k, ceil(v * 0.3333333))
    per = max(1, round(1 / k))
    pv = pages_fetched(v, k * ceil((v - 1) * per / n))
    ver = k * (descent + per * unit) + pv * rpc + rpc + residual
    print(f"startup={descent:.6f} U low={low:.6f} index high={leaf_high:.6f} "
          f"heap high={low + work * SEQ:.6f} V descents={k} V index pages={pv}")
    print(f"U stock={normal:.6f} U stressed={stressed:.6f} V={ver:.6f} Seq={seq:.6f}")
    # Inversion of the rounded EXPLAIN cost under the stated assumptions.
    targets = {r["plans"]["btmiss"][q + "_force_u"]["Plan"]["Total Cost"]
               for q in ("cold", "hot")}
    possible = [w for w in range(unmarked + 1) if {round(interval(w), 2)} == targets]
    assert possible == [work] and 0 < work < unmarked
    print(f"compatible heap charges (pages)={possible} implied dead range="
          f"{(work-1)*density + 1}..{work*density}")
    # A singleton bitmap on this path still touches one heap page and
    # charges one extra recheck operator plus 0.1*OP for one path row.
    # An AND would add the other bitmap plus a 100*OP intersection.
    print(f"bitmap increment per single-index plan={1.1 * OP:.6f}")
    print(f"conditional U(work=0)={interval(0):.6f} threshold Seq/1.01={seq/FUZZ:.6f} "
          f"winner={choose(interval(0), ver, seq)}")
    return descent, normal, stressed, ver, seq


def verify(r):
    descent, normal, stressed, ver, seq = costs(r)
    totals = {}
    alternatives = {"cold": set(), "hot": set()}
    for version in r["order"]:
        u = stressed if version in PRESSURE else normal
        price = {"U": u, "V": ver, "S": seq}
        winner = choose(u, ver, seq)
        totals[version] = []
        for q in ("cold", "hot"):
            hits = []
            for suffix, expected in (("", winner), ("_force_u", "U"), ("_force_ver", "V")):
                rec = r["plans"][version][q + suffix]
                z = rec["Plan"]
                name = LABEL[z.get("Index Name", z["Node Type"])]
                assert name == expected and not z["Disabled"]
                assert z["Node Type"] == ("Seq Scan" if name == "S" else "Index Scan")
                assert z["Actual Rows"] == z["Actual Loops"] == z["Plan Rows"] == 1
                assert z["Total Cost"] == round(price[name], 2)
                assert z["Startup Cost"] == (0 if name == "S" else round(descent, 2))
                assert z.get("Index Searches", 0) == {"U": 1, "V": 2, "S": 0}[name]
                b = sum(z[s + " " + op + " Blocks"]
                        for s in ("Shared", "Local") for op in ("Hit", "Read"))
                assert b == z["Shared Hit Blocks"] > 0
                assert z["Rows Removed by Filter"] == (r["params"]["n"]-1 if name == "S" else 0)
                hits.append(b)
            alternatives[q].add(tuple(hits[1:]))
            auto = r["plans"][version][q]
            totals[version].append(hits[0])
            print(f"{version:8} {q:4} {winner} B(auto/U/V)={hits} "
                  f"R={hits[0]/min(hits):.3f} "
                  f"plan/exec ms={auto['Planning Time']:.3f}/{auto['Execution Time']:.3f}")
    assert all(len(v) == 1 for v in alternatives.values())
    (uc, vc), = alternatives["cold"]
    (uh, vh), = alternatives["hot"]
    assert uc < vc == vh < uh
    print(f"conditional U/V equal expected B at hot share={(vc-uc)/(uh-uc):.3f}")
    ratios = [a / b for a, b in zip(totals["btmiss"], totals["base"])]
    print(f"btmiss/base B cold={ratios[0]} hot={ratios[1]} "
          f"per-load geometric={sqrt(ratios[0]*ratios[1]):.6f}")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python without -O so validation remains active")
    verify(load())
