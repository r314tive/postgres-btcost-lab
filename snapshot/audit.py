"""Read-only cross-check of a paired B-tree archive. No PostgreSQL required.

Usage: python audit.py [unpacked-directory]
Only stdlib is imported. The archived Python, SQL and patches are never run.
This tests internal consistency, not provenance or the contents of VM binaries.
"""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import random
import re
import sys


BASE = "9a96fa1fb5bb"
PROTECTED = ("guest.py", "versions_sweep.py", "wide_sweep.py",
             "protocol.py", "runner.py", "compile.sh")
BLOCKS = [s + " " + a + " Blocks" for s in ("Shared", "Local") for a in ("Hit", "Read")]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def same(actual, expected, what):
    if actual != expected or isinstance(actual, bool) != isinstance(expected, bool):
        raise ValueError(f"{what}: got {repr(actual)[:160]}, expected {repr(expected)[:160]}")


def unique(pairs):
    d = dict(pairs)
    require(len(d) == len(pairs), "duplicate JSON key")
    return d


def load(path):
    data = path.read_bytes()
    if path.suffix == ".gz":
        data = gzip.decompress(data)
    return json.loads(data, object_pairs_hook=unique)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(root, required):
    """Only sealed snapshots have a checksum manifest, not the live directory."""
    path = root / "SHA256SUMS"
    if not path.is_file():
        return 0
    names = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        candidate = (root / name).resolve()
        require(root.resolve() in candidate.parents and name not in names,
                f"invalid manifest path: {name}")
        same(sha(candidate), digest, name)
        names.add(name)
    require(required <= names, f"missing manifest entries: {sorted(required - names)[:5]}")
    return len(names)


def check_csv(path, files):
    """On a sealed snapshot also reconcile the exported decision rows."""
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(stream)
        for f in files:
            s = load(f)
            for name, scores in s["scores"].items():
                eligible = int(all(row["valid"] for row in scores.values()))
                for version, x in scores.items():
                    expected = dict(id=s["id"], kind=s["kind"], family=s["params"]["family"],
                                    block=s["block"], mode=s["params"]["mode"], query=name,
                                    version=version, path=x["path"], buffers=x["b"], best=x["best"],
                                    regret=x["regret"], excess=x["excess"], eligible=eligible,
                                    base_ratio=x["b"] / scores["base"]["b"], total_cost=x["cost"],
                                    planning_ms=x["planning"], execution_ms=x["ms"],
                                    forced=json.dumps(x["forced"], sort_keys=True))
                    actual = next(rows, None)
                    same(actual, {k: str(v) for k, v in expected.items()},
                         f"decisions.csv {s['id']}/{name}/{version}")
        require(next(rows, None) is None, "extra decisions.csv rows")


def check_mask(mask, target):
    require(type(mask) is list and all(re.fullmatch(r"[a-z][a-z0-9_]{0,30}", v)
                                       for v in mask), "invalid version names")
    require(len(set(mask)) == len(mask) and {"base", "tail", target} <= set(mask),
            "duplicate or missing versions")


def expected_cases(p):
    if p["family"] == "versions":
        aliases = {"u": "acct_u", "ver": "acct_ver"}
        cases = ["hot", "cold"]
        keys = [name + suffix for suffix in ("", "_force_u", "_force_ver") for name in cases]
        return keys, {name: aliases for name in cases}, ["acct_ver", "acct_u"]
    same(p["family"], "wide", "family")
    require(type(p["extra"]) is bool, "extra flag")
    indexes = ["t_u", "t_x"] + (["t_a"] if p["extra"] else [])
    groups, keys, drops = {}, [], []
    for name in ("full", "any1", "prefix"):
        if name == "prefix":
            indexes.append("t_by_id")
        groups[name] = {i: i for i in indexes}
        keys.append(name)
        for keep in indexes:
            keys.append(name + "_force_" + keep)
            drops.append(", ".join(i for i in indexes if i != keep))
    return keys, groups, drops + ["t_by_id"]


def plan_data(obj, generic):
    root = obj["Plan"]
    same(root["Actual Rows"], 1, "row count")
    same(root["Actual Loops"], 1, "root loops")
    require(all(type(root[k]) is int and root[k] >= 0 for k in BLOCKS), "bad buffer count")
    buffers = sum(root[k] for k in BLOCKS)  # children already included by EXPLAIN
    require(buffers > 0, "empty plan")
    for x in (obj["Execution Time"], obj["Planning Time"], root["Total Cost"]):
        require(type(x) in (float, int) and math.isfinite(x) and x >= 0, "invalid time/cost")
    stack, path, has_param = [root], [], False
    while stack:
        node = stack.pop()
        if "Index Name" in node:
            path.append(node["Index Name"])
        stack.extend(reversed(node.get("Plans", [])))
        for key in ("Filter", "Index Cond", "Recheck Cond"):
            has_param |= bool(re.search(r"\$[1-3]\b", node.get(key, "")))
    same(has_param, generic, "plan parameters")
    return dict(b=buffers, path="+".join(path) or root["Node Type"], cost=root["Total Cost"],
                planning=obj["Planning Time"], ms=obj["Execution Time"])


def check_scores(rec, summary, counts):
    p, probe = rec["params"], rec["probe"]
    keys, groups, drops = expected_cases(p)
    same(re.findall(r"^\\echo CASE (.+)$", probe, re.M), keys, "CASE order in SQL")
    same(re.findall(r"^DROP INDEX (.+);$", probe, re.M), drops, "forced index exclusions")
    same(re.findall(r"^SET plan_cache_mode = (.+);$", probe, re.M),
         ["force_" + p["mode"] + "_plan"], "cache mode")
    same(re.findall(r"^SET random_page_cost = (.+);$", probe, re.M), [str(p["rpc"])], "rpc")
    require(p["mode"] in ("generic", "custom") and p["rpc"] in (1.1, 4), "mode/rpc")
    same(set(summary["scores"]), set(groups), "score groups")
    for group in groups:
        same(set(summary["scores"][group]), set(rec["order"]), group + " versions")
    for v in rec["order"]:
        actual = rec["plans"][v]
        same(list(actual), keys, v + " CASE order")
        metrics = {}
        for name, plan in actual.items():
            try:
                metrics[name] = plan_data(plan, p["mode"] == "generic")
            except (KeyError, ValueError) as exc:
                raise ValueError(f"{v}/{name}: {exc}") from exc
        counts["plans"] += len(metrics)
        for group, assigned in groups.items():
            fact = metrics[group].copy()
            alternatives = {}
            for suffix, index in assigned.items():
                control = metrics[group + "_force_" + suffix]
                if control["path"] == index:
                    alternatives[suffix] = control["b"]
                else:
                    counts["unmatched_controls"] += 1
            # A request to force an index may be ineffective. Drop it from the
            # oracle exactly when the physical path fails the single-index test.
            paths = {fact["path"]} | {assigned[k] for k in alternatives}
            valid = len(paths) >= 2 and len(alternatives) == len(assigned)
            best = min([fact["b"], *alternatives.values()])
            fact.update(forced=alternatives, valid=valid, best=best,
                        excess=fact["b"] - best, regret=fact["b"] / best)
            saved = summary["scores"][group][v]
            same(set(saved), set(fact), f"{v}/{group} fields")
            for field in fact:
                same(saved[field], fact[field], f"{v}/{group}/{field}")
            counts["valid_scores" if valid else "excluded_scores"] += 1
    worst = max((row[summary["focus"]]["regret"] for row in summary["scores"].values()
                 if all(x["valid"] for x in row.values())), default=0)
    same(summary["worst"], worst, "worst eligible regret")


def check_record(rec, summary, number, frozen, signatures, masks, counts, previous):
    uid = f"t{number:06d}"
    same(summary["id"], uid, "file ID")
    if "id" in rec:
        same(rec["id"], uid, "raw ID")
    for key in ("order", "params", "block", "patches"):
        same(rec[key], summary[key], key)
    order, p, blind = rec["order"], rec["params"], summary["kind"] == "blind"
    check_mask(order, summary["focus"])
    same(list(rec["plans"]), order, "version execution order")
    same(list(rec["patches"]), order, "version build order")
    same(rec["patches"], {k: signatures[k] for k in order}, "source signatures")
    # Undo the seeded shuffle to compare historical masks even after policy changes.
    perm = list(range(len(order)))
    random.Random(78487 + number).shuffle(perm)
    original = [v for _, v in sorted(zip(perm, order))]
    if blind:
        require(frozen is not None, "blind record without frozen.json")
        same(original, frozen["versions"], "blind version order")
        same(summary["focus"], frozen["target"], "blind target")
    else:
        require(not counts["blind"], "exploration after blind phase")
        expected = "anchor" if number < 8 else "neighbor" if number % 4 == 3 else "grid"
        if summary["kind"] == "retest":
            parent = summary["parent"]
            require(parent in previous, "missing or future retest parent")
            same((summary["block"], p), previous[parent], "retest parameters")
        else:
            same(summary["kind"], expected, "sampling phase")
        same(original, masks.setdefault(frozenset(order), original), "seeded version order")
        if summary["kind"] == "neighbor":
            require(re.fullmatch(r"t\d{6}", summary["parent"]) and
                    max(0, number - 160) <= int(summary["parent"][1:]) < number,
                    "invalid neighbor parent")
    require(rec["block"] in (8, 32), "invalid block size")
    if p["family"] == "versions":
        require(p["horizon"] in ("held", "dirty", "clean"), "horizon")
        names = {"acct", "acct_u", "acct_ver"}
    else:
        names = {"t", "t_u", "t_x"} | ({"t_a"} if p["extra"] else set())
    same(rec["pin"], int(p.get("horizon") == "held"), "prepared transaction")
    same(sorted(x["relname"] for x in rec["physical"]), sorted(names), "physical relations")
    for x in rec["physical"]:
        require(x["bytes"] > 0 and x["bytes"] % (rec["block"] * 1024) == 0,
                "unaligned relation size")
    check_scores(rec, summary, counts)
    previous[uid] = (summary["block"], p)
    counts[summary["kind"]] += 1
    counts["pairs"] += 1


def audit(root):
    records, summaries = root / "records", root / "summaries"
    require(records.is_dir() and summaries.is_dir(), "expected records/ and summaries/")
    # The writer publishes gzip first, JSON second, both by rename. Scan raw
    # first so an incoming pair cannot manufacture an orphaned summary.
    raw_ids = {f.name[:-8] for f in records.glob("*.json.gz")}
    files = sorted(summaries.glob("*.json"))
    require(files, "no completed pairs")
    dangling = raw_ids - {f.stem for f in files}
    require(dangling <= {f"t{len(files):06d}"}, f"unpaired raw records: {sorted(dangling)[:8]}")
    policy = load(root / "policy.json")
    check_mask(policy["versions"], policy["target"])
    signatures = {f.stem: sha(f) for f in root.glob("*.patch")}
    required = {"policy.json", "decisions.csv"} | {v + ".patch" for v in signatures}
    signatures["base"] = BASE
    require(set(policy["versions"]) <= set(signatures), "missing active patch")
    frozen = load(root / "frozen.json") if (root / "frozen.json").is_file() else None
    if frozen is not None:
        required.update((*PROTECTED, "frozen.json"))
        check_mask(frozen["versions"], frozen["target"])
        same(frozen["hashes"], {v: signatures[v] for v in frozen["versions"] if v != "base"},
             "frozen patches")
        same(frozen["protocol"], {name: sha(root / name) for name in PROTECTED}, "frozen protocol")
    masks = {frozenset(policy["versions"]): policy["versions"]}
    previous = {}
    counts = Counter(pending=len(dangling), frozen=int(frozen is not None),
                     blind=0, unmatched_controls=0, excluded_scores=0)
    for i, path in enumerate(files):
        same(path.stem, f"t{i:06d}", "contiguous IDs")
        try:
            raw = records / (path.stem + ".json.gz")
            required.update((f"records/{raw.name}", f"summaries/{path.name}"))
            check_record(load(raw), load(path), i, frozen, signatures, masks, counts, previous)
        except Exception as exc:
            raise ValueError(f"{path.stem}: {exc}") from exc
    counts["checksums"] = manifest(root, required)
    if counts["checksums"]:
        check_csv(root / "decisions.csv", files)
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parent)
    try:
        print("OK", json.dumps(audit(parser.parse_args().root), sort_keys=True))
    except Exception as error:
        print("FAIL:", error, file=sys.stderr)
        sys.exit(1)
