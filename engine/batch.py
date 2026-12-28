"""Resumable single-worker Workbench queue. Each receipt lives on disk before emitting progress."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import random
import re
import sys
import time

from trial import LAB, VAR, run, sha, require

CASES = ("t002643", "t002808", "t002827", "t002844", "t002854")
ARMS = ("pinned-analyze", "pinned-vacuum", "released-analyze", "released-vacuum")
BUILDS = ("base", "v2", "tail", "project")


def jobs(cases, arms, builds, reps, seed):
    cells = [(k, a) for k in cases for a in arms]
    rng = random.Random(seed)
    rng.shuffle(cells)
    first = []
    for case, arm in cells:
        order = list(builds)
        rng.shuffle(order)
        first.extend((case, arm, b) for b in order)
    return [(*t, rep) for rep in range(reps)
            for t in (first if rep % 2 == 0 else first[::-1])]


def b(row, label):
    p = row["plans"][label]["Plan"]
    return sum(p.get(f"{s} {op} Blocks", 0) for s in ("Shared", "Local") for op in ("Hit", "Read"))


def aa_gate(rows):
    def signature(r):
        def shape(p):
            return (p["Node Type"], p.get("Index Name"), tuple(shape(q) for q in p.get("Plans", [])))
        return {k: (b(r, k), shape(p["Plan"])) for k, p in r["plans"].items()}
    require(len(rows) == len(CASES)*2, "A/A incomplete")
    for case in CASES:
        left, right = sorted((r for r in rows if r["case"] == case), key=lambda r:r["rep"])
        require(left["binary_sha"] == right["binary_sha"] and signature(left) == signature(right),
                f"inspect A/A before continuing: {case}")


def execute(stage, queue, folder):
    start = time.monotonic()
    sources = LAB / folder
    hashes = dict(row.split("  ", 1)[::-1] for row in (sources / "SHA256SUMS").read_text().splitlines())
    catalog = {v: sha((VAR / v / "bin/postgres").read_bytes()) for v in set(t[2] for t in queue)}
    require(len(set(catalog.values())) == len(catalog), "duplicate builds")
    recipe = dict(stage=stage, queue=queue, binaries=catalog, sql=hashes,
                  code={k:sha((LAB / k).read_bytes()) for k in ("trial.py", "batch.py")})
    data = json.dumps(recipe, indent=1, sort_keys=True).encode()+b"\n"
    dest = LAB / "results" / stage
    dest.mkdir(parents=True, exist_ok=True)
    spec = dest / "schedule.json"
    if not spec.exists():
        spec.write_bytes(data)
    require(spec.read_bytes() == data, "stage is sealed with different inputs")
    rows = []
    for i, (case, arm, build, rep) in enumerate(queue):
        path = dest / ("%04d.json" % i)
        name = f"{case}-{arm}.sql"
        if path.exists():
            row = json.loads(path.read_bytes())
        else:
            if (LAB / "pause").exists():
                raise SystemExit("Paused at a completed workload boundary")
            body = (sources / name).read_bytes()
            require(sha(body) == hashes[name], name)
            row = run(case, arm, build, rep, body)
            row.update(stage=stage, index=i)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(json.dumps(row, separators=(",", ":"), sort_keys=True).encode()+b"\n")
            tmp.replace(path)
        require((row["case"], row["arm"], row["build"], row["rep"]) == queue[i]
                and row["binary_sha"] == catalog[build] and row["source_sha"] == hashes[name], path)
        rows.append(row)
        print(stage, i+1, len(queue), case, arm, build, rep, b(row,"cold"), b(row,"hot"),
              round(time.monotonic()-start,1), flush=True)
    if stage == "aa":
        aa_gate(rows)
    (dest / "complete").write_text(sha(data)+"\n")
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage")
    cli.add_argument("--folder", default="cases")
    cli.add_argument("--builds", nargs="+", default=BUILDS)
    cli.add_argument("--cases", nargs="+", default=CASES)
    cli.add_argument("--reps", type=int, default=2)
    args = cli.parse_args()
    require(all(re.fullmatch(r"[a-z][a-z0-9_]{0,40}", k)
                for k in (args.stage, args.folder, *args.cases, *args.builds)), "invalid names")
    require(1 <= args.reps <= 4, "replications")
    lock = (LAB / "batch.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if args.stage == "matrix":
        execute("aa", jobs(CASES, ["released-analyze"], ["base"], 2, 2820), "cases")
    execute(args.stage, jobs(args.cases, ARMS, args.builds, args.reps, 2821), args.folder)
