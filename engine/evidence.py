"""Pack or verify the actual workload receipts. Offline checks use only the standard library."""
import argparse
import gzip
from itertools import product
import json
from pathlib import Path
import random
import re

import design
import paired
import series
import horizon
import freeze
import cross
from trial import sha, CONF, PG_REV, WB_REV, wrap, require
from seen_design import transform

HERE = Path(__file__).resolve().parent
SAVED = HERE / "evidence"
PRE_OBS = "7a630c124921f81ca3e1552c000ff28d152e95843d9b9da16b1dfda96e2d1658"
BASE = ("aa", "matrix", "bridge", "initial", "prior7", "prior8")
BUILDS = dict(aa=["base"], matrix=paired.BUILDS, bridge=["bridge"],
              initial=["project", "bridge"], prior7=["project", "seen"], prior8=["project", "seen"])


def load(blob):
    return json.loads(blob, object_pairs_hook=paired._decode)


def expected_order(stage, cases, arms, builds, reps, directory):
    # Independent replay of batch.jobs, without importing Linux fcntl.
    seeds = dict(aa=2820,matrix=2821,bridge=2822,initial=2823,
                 prior7=2821,prior8=2821,horizon=2821,series=2826,cross=2821)
    if stage in seeds:
        seed = seeds[stage]
    else:
        seed = load((directory/"holdout.json").read_bytes())["seed"] + list(freeze.STAGES).index(stage)
    rng = random.Random(seed)
    groups = list(product(cases,arms))
    rng.shuffle(groups)
    first = []
    for pair in groups:
        order = list(("bridge","project") if stage=="initial" else builds)
        rng.shuffle(order)
        first.extend((*pair,v) for v in order)
    return [(*t,j) for j in range(reps) for t in (first if j==0 else reversed(first))]


def check_source(stage, directory):
    if stage == "cross":
        return cross.CASES, cross.BUILDS, cross.cells()
    if stage == "horizon":
        return horizon.CASES, horizon.BUILDS, horizon.cells()
    if stage == "series":
        files = design.matrix.build()
        names = [c + "-" + series.ARM + ".sql" for c in series.CASES]
        return series.CASES, series.BUILDS, {k: series.program(files[k]) for k in names}
    if stage in BASE:
        cells = design.matrix.build()
        if stage == "initial":
            cells = {k: design.first(b) for k, b in cells.items()}
        if stage in ("prior7", "prior8"):
            cells = {k: transform(b, stage == "prior7") for k, b in cells.items()}
        return paired.CASES, BUILDS[stage], cells
    frozen = load((directory / "holdout.json").read_bytes())
    spec = design.generate(frozen["seed"])
    require(spec == frozen["fixtures"], "holdout fixtures")
    require(stage in frozen["stages"], stage)
    mode = frozen["stages"][stage]["mode"]
    cells = design.expand(spec)
    if mode == "first":
        cells = {k: design.first(b) for k, b in cells.items()}
    elif mode in ("prior7", "prior8"):
        cells = {k: transform(b, mode == "prior7") for k, b in cells.items()}
    else:
        require(mode == "steady", mode)
    return list(spec), frozen["stages"][stage]["builds"], cells


def validate(stage, meta, rows, directory, binaries, cli):
    cases, builds, files = check_source(stage, directory)
    arms = [paired.RA] if stage in ("aa", "series") else paired.ARMS
    if stage == "horizon":
        arms = horizon.ARMS
    if stage == "cross":
        arms = cross.ARMS
    reps = 2 if stage in ("aa", "matrix", "bridge", "series", "horizon", "cross") else 1
    want = set(product(cases, arms, builds, range(reps)))
    queue = list(map(tuple, meta["queue"]))
    require(meta["stage"] == stage and len(queue) == len(want) == len(rows) and set(queue) == want, stage)
    require(queue==expected_order(stage,cases,arms,builds,reps,directory), "queue seed "+stage)
    if reps == 2:
        n = len(rows)//2
        require([r[:3] for r in queue[:n]] == [r[:3] for r in reversed(queue[n:])], "mirror")
    require(meta["sql"] == {k: sha(b) for k, b in files.items()}, "SQL manifest")
    trials = {sha((HERE / "trial.py").read_bytes())}
    if stage in ("aa","matrix","bridge","initial"):
        trials.add(PRE_OBS)
    if stage == "series":
        require(meta["code"]["series.py"] == sha((HERE / "series.py").read_bytes()), "series revision")
    require(meta["code"]["trial.py"] in trials, "trial revision")
    require(meta["code"]["batch.py"] == sha((HERE / "batch.py").read_bytes()), "queue revision")
    require(set(meta["binaries"]) == set(builds), "binary inventory")
    for v, digest in meta["binaries"].items():
        require(re.fullmatch(r"[a-f0-9]{64}", digest) and binaries.setdefault(v, digest) == digest, v)
    require(len(binaries) == len(set(binaries.values())), "duplicate binary")
    for i, (r, job) in enumerate(zip(rows, queue)):
        case, arm, build, rep = job
        require((r["case"],r["arm"],r["build"],r["rep"],r["index"],r["stage"]) == (*job,i,stage), job)
        sql = files[case + "-" + arm + ".sql"]
        require(r["source_sha"] == sha(sql) and r["script_sha"] == sha(wrap(sql.decode()).encode()), job)
        require(r["config_sha"] == sha(CONF.encode()) and r["binary_sha"] == binaries[build], job)
        require(r["postgres"] == PG_REV and r["workbench"] == WB_REV and
                re.fullmatch(r"[a-f0-9]{64}", r["cli_sha"]) and r["cli_sha"] == cli, job)
        wb = r["wb"]
        require(wb["requires_postgres"] is True and wb["status"] == "passed" and wb["exit_code"] == 0
                and wb["workload_spec"] == "sql/bt" and wb["workload_kind"] == "sql"
                and wb["finished_at"] >= wb["started_at"] and wb["duration_ms"] >= 0, job)
        cat = r["catalog"]
        require(cat["pin"] == int(arm.startswith("pinned-")) and cat["block"] == 8192, job)
        hot = int(re.search(rb"EXECUTE bt_probe\('[^']+', (\d+)\)", sql)[1])
        require(r["result"] == {"pins":0,"keys":[[1,"7",hot,"x"],[1,"8",8,"x"]]}, job)
        require(set(r["plans"]) == set(paired.QUERIES), job)
        for q, plan in r["plans"].items():
            m = paired.measure(plan)
            if "_force_" in q:
                require(m.shape in (("U","BU","OU") if q.endswith("_u") else ("V","BV","OV")), job)
        require(("prior" in cat) == (b"\\echo OBS prior" in sql), job)
        if "prior" in cat:
            require(paired.measure(cat["prior"]).shape == "U", job)
        require(("visits" in r) == (stage == "series"), job)
        if stage == "series":
            require(len(r["visits"]) == series.N - 1, job)
            for visit in r["visits"]:
                paired.measure(visit)
    if stage == "aa":
        for case in cases:
            a, b = [r for r in rows if r["case"] == case]
            require(all(paired.measure(a["plans"][q]) == paired.measure(b["plans"][q])
                        for q in paired.QUERIES), "A/A drift "+case)


def export(source, stage, target):
    folder = source / "results" / stage
    meta = (folder / "schedule.json").read_bytes()
    require((folder / "complete").read_text().strip() == sha(meta), "unfinished "+stage)
    body = (source / (stage+".jsonl")).read_bytes()
    require(body == b"".join(p.read_bytes() for p in sorted(folder.glob("[0-9][0-9][0-9][0-9].json"))), stage)
    # Receipts and plans only. Never copy a runtime, connection environment or process log.
    require(not re.search(rb"(?i)password|authorization|/home/|/tmp/|[A-Z]:[\\/]|@gmail|\.pem\b|\.ssh/", body),
            "unexpected machine-specific field")
    rows = [load(s) for s in body.splitlines()]
    validate(stage, load(meta), rows, target, {}, rows[0]["cli_sha"])
    target.mkdir(exist_ok=True, parents=True)
    for name, blob in [(stage+".json",meta),(stage+".jsonl.gz",gzip.compress(body,mtime=0))]:
        dest = target / name
        if not dest.exists():
            dest.write_bytes(blob)
        else:
            # gzip metadata and deflate encoding may vary across Python/zlib versions.
            if name.endswith(".gz"):
                require(gzip.decompress(dest.read_bytes())==body, "changed archived content "+name)
            else:
                require(dest.read_bytes() == blob, "changed archived file "+name)


def verify(directory=SAVED):
    packed = {}
    seen = {}
    cli = None
    for p in sorted(directory.glob("*.jsonl.gz")):
        stage = p.name.split(".")[0]
        meta = load((directory / (stage+".json")).read_bytes())
        rows = [load(s) for s in gzip.decompress(p.read_bytes()).splitlines()]
        cli = cli or rows[0]["cli_sha"]
        validate(stage, meta, rows, directory, seen, cli)
        packed[stage] = rows
    require({"aa","matrix"} <= packed.keys(), "missing baseline")
    if (directory / "holdout.json").exists():
        spec = load((directory / "holdout.json").read_bytes())
        require(spec["hashes"] == freeze.recipe() and spec["stages"] == freeze.STAGES, "frozen inputs")
        require(set(spec["binaries"]) == {"project","bridge","seen"}, "freeze inventory")
        require(set(spec["stages"]) <= set(packed), "missing validation stage")
        require(all(seen[v] == h for v,h in spec["binaries"].items()), "binary differs from freeze")
    return packed


def checksums(target):
    return "".join(sha(p.read_bytes())+"  "+p.name+"\n"
                   for p in sorted(target.iterdir()) if p.is_file() and p.name != "SHA256SUMS")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--collect", type=Path)
    ap.add_argument("--stages", nargs="+", default=["aa","matrix"])
    ap.add_argument("--dir", type=Path, default=SAVED)
    args = ap.parse_args()
    if args.collect:
        for k in args.stages:
            require(re.fullmatch("[a-z][a-z0-9_]*", k), k)
            export(args.collect, k, args.dir)
    rows = verify(args.dir)
    manifest = args.dir / "SHA256SUMS"
    if args.collect:
        manifest.write_bytes(checksums(args.dir).encode())
    require(manifest.read_bytes() == checksums(args.dir).encode(), "checksums")
    report = paired.render(paired.analyze(rows["matrix"])).encode()
    file = args.dir.parent / "matrix.md"
    if args.collect:
        file.write_bytes(report)
    require(file.read_bytes() == report, "matrix report differs")
    for name, records in rows.items():
        print(name, len(records), "workloads",
              sum(6+int("prior" in r["catalog"])+len(r.get("visits", [])) for r in records), "plans")
