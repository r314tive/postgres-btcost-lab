"""Offline accounting for one serial, full U scan and two later bitmap scans.

Read-only. Requires just the cold_leaf and cold_switch archive files.
Optionally verify the already available official Git archive with --pg-tar.
Run with: python3 -B notes/horizon_source.py
"""
from hashlib import sha256
from itertools import product
from pathlib import Path
import argparse
import gzip
import json
import tarfile

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"
REV = "9a96fa1fb5bb237355a81ae9580365c4193bb0fe"
PATCH = "45e6a929a62adfbff7e23f11a87448490fbf33c57a177754c0e8f42a8bc62e60"
DATA_SHA = "073a901fbb131d193c83e54aae229fd1770c54c22273abc2e86a8fe3aad75aa6"
SRC_SHA = "13f92112fdaf178056312a5e3bd9372fb0aa3a3ea292ee6a04facc2490dad44e"
SRC = """backend/access/heap/heapam.c
backend/access/heap/heapam_handler.c
backend/access/heap/heapam_indexscan.c
backend/access/heap/heapam_visibility.c
backend/access/heap/pruneheap.c
backend/access/index/genam.c
backend/access/index/indexam.c
backend/access/nbtree/nbtpage.c
backend/access/nbtree/nbtreadpage.c
backend/access/nbtree/nbtree.c
backend/access/nbtree/nbtsearch.c
backend/access/nbtree/nbtutils.c
backend/access/table/tableam_indexscan.c
backend/access/transam/twophase.c
backend/commands/explain.c
backend/executor/instrument.c
backend/executor/nodeBitmapIndexscan.c
backend/executor/nodeIndexscan.c
backend/nodes/tidbitmap.c
backend/storage/buffer/bufmgr.c
backend/storage/ipc/procarray.c
backend/utils/adt/selfuncs.c
include/access/tableam_indexscan.h
include/storage/itemid.h""".split()


def fingerprint(pairs):
    h = sha256()
    for name, data in pairs:
        h.update(name.encode())
        h.update(sha256(data).digest())
    return h.hexdigest()


def source(path):
    with tarfile.open(path, "r:*") as archive:
        assert archive.pax_headers.get("comment") == REV
        files = ["src/" + f for f in SRC]
        assert fingerprint((f, archive.extractfile(f).read()) for f in files) == SRC_SHA
    print(f"Matched {len(files)} source files at {REV}")


def read_all():
    files = [f"cold_leaf-pin{pin}-i{i}" for pin, i in product(range(2), repeat=2)]
    files += [f"cold_switch-{trial}-{version}-{release}-i{i}"
              for trial, version, release, i in product(
                  ("t002643", "t002654"), ("base", "btmiss"), range(2), range(2))]
    data = {}
    for stem in sorted(files):
        path = EVIDENCE / (stem + ".json.gz")
        data[path.name] = gzip.decompress(path.read_bytes())
    assert fingerprint(data.items()) == DATA_SHA
    for name, raw in data.items():
        doc = json.loads(raw)
        versions = [v["v"] for v in doc["parts"]]
        assert versions == doc["params"]["order"]
        assert doc["patches"] == {v: {"base": REV[:12], "btmiss": PATCH}[v]
                                  for v in versions}
        for part in doc["parts"]:
            assert len(doc["labels"]) == len(part["plans"])
            events = [(label, blob["Plan"]) for label, blob in zip(doc["labels"], part["plans"])]
            yield name, doc["params"], part["v"], events


def buffers(node):
    return sum(node[scope + " " + action + " Blocks"]
               for scope in ("Shared", "Local") for action in ("Hit", "Read"))


def bitmap(plan, tids):
    assert plan["Node Type"] == "Bitmap Heap Scan"
    assert plan["Actual Rows"] == plan["Actual Loops"] == 1
    assert plan["Lossy Heap Blocks"] == 0
    child, = plan["Plans"]
    assert child["Node Type"] == "Bitmap Index Scan" and child["Index Name"] == "acct_u"
    assert child["Actual Rows"] == tids and child["Actual Loops"] == child["Index Searches"] == 1
    return buffers(child), plan["Exact Heap Blocks"]


def plain(plan):
    assert plan["Node Type"] == "Index Scan" and plan["Index Name"] == "acct_u"
    assert plan["Actual Rows"] == plan["Actual Loops"] == plan["Index Searches"] == 1
    assert plan["Scan Direction"] == "Forward"


def check_leaf(p, version, events):
    tags = [label[0] for label, _ in events]
    assert tags[0] == tags[-1] == "catalog" and events[0][1] == events[-1][1]
    h = events[0][1]["files"]["acct"][2]
    pages = [d["pages"] for (label,), d in events if label == "leaves"]
    counts = [d for (label,), d in events if label == "counts"]
    assert len(pages) == len(counts) == 9
    assert [x["gid"] for x in counts] == [1]*3 + [p["pin"]]*6
    assert len({x["dead"] for x in counts}) == 1
    old = p["p"]["updates"] + 1
    k = sum(x["chain"] > 0 for x in pages[0])
    assert sum(x["chain"] for x in pages[0]) == old
    assert sum(x["entries"] for x in pages[0]) == old + p["p"]["n"] - 1
    assert (len(pages[0]), k, h) == (50, 48, 64)
    static = ("blkno", "entries", "free_size", "chain", "layout")
    baseline = [[x[key] for key in static] for x in pages[0]]
    assert len(set(x["blkno"] for x in pages[0])) == len(baseline)
    for ps in pages:
        assert [[x[key] for key in static] for x in ps] == baseline
        assert all(x["killed"] == x["marked"] == x["dead_items"] <= x["chain"] for x in ps)
        assert all(x["btpo_flags"] == (65 if x["marked"] else 1) for x in ps)

    # Count candidates from the *preceding* snapshot only. A matching ordinary
    # index item has one TID. INCLUDE prevents B-tree posting lists here.
    def candidates(ps):
        return sum(x["chain"] - x["marked"] for x in ps)

    assert candidates(pages[0]) == old
    stage, outcomes, costs = 0, [], set()
    for (method,), plan in events:
        if method not in ("bitmap", "plain"):
            continue
        if stage == 2:  # standalone horizon change or its control
            assert pages[stage] == pages[stage+1]
            stage += 1
        before, after = pages[stage:stage+2]
        c0, c1 = counts[stage:stage+2]
        tids = candidates(before)
        assert c1["read"] - c0["read"] == tids and c1["scans"] - c0["scans"] == 1
        assert c1["fetched"] - c0["fetched"] == int(method == "plain")
        assert (method == "plain") == bool(p["plain"] and stage == 5)
        if method == "plain":
            plain(plan)
            assert stage == 5 and p["plain"]
            if not c0["gid"]:
                changed = sum(a["marked"] > b["marked"] for b, a in zip(before, after))
                assert changed == k and candidates(after) == 1
                assert sum(a["entries"] == a["marked"] for a in after) == k-1
                survivor, = [a for a in after if a["chain"] > a["marked"]]
                assert survivor["marked"] > 0 and survivor["blkno"] == 91
                assert buffers(plan) - outcomes[-1] == k-1
                assert plan["Shared Dirtied Blocks"] == 0  # can mark already dirty buffers
            else:
                assert before == after and buffers(plan) == outcomes[-1]
        else:
            assert before == after
            ib, exact = bitmap(plan, tids)
            assert ib == k+1 and exact == (1 if tids == 1 else h)
            costs.add(plan["Total Cost"])
            # Preserve the first post-release extra hit, without assigning it
            # to a specific buffer using only EXPLAIN.
            assert buffers(plan) - ib - exact == int(stage == 3 and not c0["gid"])
        stage += 1
        outcomes.append(buffers(plan))
    assert stage == 8 and len(outcomes) == 7 and len(costs) == 1
    print(f"pages {p['tag']} {version:6} last B={outcomes[-3:]} "
          f"TIDs={old}->{candidates(pages[-1])} bitmap cost={costs.pop()}")


def check_switch(p, version, events):
    # No pageinspect here. Use only a preceding warm M to set the baseline.
    keyed = {tuple(label): node for label, node in events}
    prior = keyed["u", 1, 4, "hot"]
    old = p["p"]["updates"] + 1
    ib, h = bitmap(prior, old)
    assert buffers(prior) == ib + h
    k = ib - 1  # conditional on a two-level tree and one root access
    effect = p["release"] and p["plain"]
    extra = k - 1 if effect else 0
    expected = [ib+h+extra] + [ib + (1 if effect else h)]*2
    selected = []
    stats = {j: node for (label, phase, j, _), node in events if label == "stats" and phase == 2}
    for pos, j in enumerate((1, 2, 4)):
        node = keyed["u", 2, j, "hot"]
        before, after = stats[j-1], stats[j]
        assert after["horizon"] == 1 - p["release"] and after["hot"] == 0
        tids = 1 if pos > 0 and effect else old
        assert after["idx"]["acct_u"][1] - before["idx"]["acct_u"][1] == tids
        if pos == 0 and p["plain"]:
            plain(node)
            # Observed in these runs only. Dirty counters are not reliable
            # estimators for the number of pages with new LP_DEAD marks.
            assert node["Shared Dirtied Blocks"] == extra
        else:
            assert bitmap(node, tids) == (ib, 1 if tids == 1 else h)
        selected.append(buffers(node))
    assert selected == expected
    if effect:
        print(f"switch {p['source']} {version:6} K={k} H={h} predicted={expected} actual={selected}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-tar", type=Path, help="optional official git archive, read in memory")
    args = parser.parse_args()
    if args.pg_tar:
        source(args.pg_tar)
    nleaf = nswitch = 0
    for name, params, version, events in read_all():
        if name.startswith("cold_leaf-"):
            check_leaf(params, version, events)
            nleaf += 1
        else:
            check_switch(params, version, events)
            nswitch += 1
    assert (nleaf, nswitch) == (8, 16)
    print("OK: 72 snapshots, 56 leaf-run plans, 48 subsequent switch-run plans in 16 arms.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to keep the checks active")
    main()
