"""Local U/V/Seq sweep around t000455, with a fixed one-tenant fixture.

The original setting is repeated to obtain a measured Seq Scan control.
For its ten-page heap, S = 10 + 78 * .015 = 11.17. With the same index
shape V is about 3 * rpc + .5625. Sample both the 1.01 fuzzy comparison
near 3.499 and the unadjusted crossing near 3.536, then vary heap growth.
"""
import json
import math
import sys

if __package__:
    from . import tenant
else:
    import tenant

original = tenant.render
NAMES = ["base", "cap", "occupancy", "locality"]
PREFIX = "smallheap-"
# Prices in hundredths give exact, stable filenames; no fitting to new outcomes.
DESIGN = ([(2703, price) for price in (400, 110, 349, 350, 353, 354)]
          + [(u, price) for u in (2200, 2550, 2900, 3200) for price in (400, 350)])


def jobs():
    source = json.loads((tenant.ROOT / "summaries" / "t000455.json").read_bytes())
    if source["block"] != 32 or source["params"]["updates"] != 2703:
        raise ValueError("unexpected t000455 anchor")
    for updates, cents in DESIGN:
        rpc = 4 if cents == 400 else cents / 100
        yield (f"v455-u{updates:04d}-r{cents:03d}", source["block"],
               dict(source["params"], tenants=1, updates=updates, rpc=rpc))


def render(p):
    fixed = dict(family="versions", horizon="held", mode="custom", n=78,
                 include=True, padding=1800, bloat=91731, tenants=1)
    if any(p[k] != expected for k, expected in fixed.items()):
        raise ValueError("expected the one-tenant t000455 fixture")
    if (p["updates"], p["rpc"]) not in {(u, cents / 100) for u, cents in DESIGN}:
        raise ValueError("unknown small-heap setting")
    # The parent validates only rpc=4 and 1.1. Change the single session
    # setting in the probe, leaving all data creation SQL untouched.
    sql = original(dict(p, rpc=4))
    marker = "SET random_page_cost = 4;"
    if sql.count(marker) != 1 or sql.count("\\echo CASE ") != 8:
        raise ValueError("tenant fixture changed")
    if sql.count(f"7', {1000 + p['updates']})") != 4 or sql.count("8', 8)") != 4:
        raise ValueError("unexpected probe keys")
    return sql.replace(marker, f"SET random_page_cost = {p['rpc']};")


def audit(names=NAMES, prefix=PREFIX):
    # tenant.cases checks identity of inputs, patches, setup and probe, plus
    # pin, counters across builds, tenant counts and all three forced paths.
    seen = {}
    checked = wrong = seq = 0
    for tag, rec, scores in tenant.cases(names, prefix, jobs, render):
        u = rec["params"]["updates"]
        if any(c["n_tup_upd"] != u for c in rec["counters"].values()):
            raise ValueError(f"{tag}: update count mismatch")
        for label in ("hot", "cold"):
            controls = {tuple(sorted(x["forced"].items())) for x in scores[label].values()}
            if len(controls) != 1 or not all(x["match"] for x in scores[label].values()):
                raise ValueError(f"{tag}/{label}: inconsistent physical controls")
        if seen.setdefault(u, rec["setup"]) != rec["setup"]:
            raise ValueError(f"{tag}: changing rpc changed the load")
        h = next(x for x in rec["physical"] if x["relname"] == "acct")
        # Equations in smallheap.md are specific to this one-tenant fixture.
        H, r = h["relpages"], rec["params"]["rpc"]
        d, a, c = .2675, .0075, .0125
        L, T = d+a+2*r, d+H*a+(H+1)*r
        for label in ("hot", "cold"):
            for v, result in scores[label].items():
                U = dict(base=d+a+5*r+c, cap=L+2*r+c,
                         occupancy=math.sqrt(L*T)+c, locality=math.sqrt(L*T)+c)
                price = dict(u=U[v], ver=3*r+2*(d+a)+c, seq=H+78*.015)
                assert all(abs(result["costs"][k]-price[k]) <= .005001 for k in price)
                chosen = result["path"]
                assert result["costs"][chosen] == rec["plans"][v][label]["Plan"]["Total Cost"]
                wrong += chosen != min(price, key=price.get)
                assert price["u"] > price["ver"]
                assert chosen == ("ver" if 1.01*price["ver"] < price["seq"] else "seq")
                seq += chosen == "seq"
                checked += 1
        print(tag, "heap", h["relpages"], "rows", h["reltuples"],
              "paths hot/cold", {v: (scores["hot"][v]["path"], scores["cold"][v]["path"])
                                 for v in names})
    assert (checked, wrong, seq) == (112, 24, 72)
    print(3*checked, "prices", checked, "matched with 1.01", wrong, "errors without 1.01")
    tenant.audit(names, prefix, jobs, render)


if __name__ == "__main__":
    if "--guest" in sys.argv:
        tenant.render = render
        tenant.guest_run()
    else:
        audit()
