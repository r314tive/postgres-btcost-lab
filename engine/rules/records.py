"""Verify the frozen workloads before computing any timing differences."""
from pathlib import Path
import gzip
import importlib.util
import io
import json
import re
import tarfile

import inputs
import allocperf
import audit_runs
import patches
import run_signal
import safety
import trial
from evidence import digest, require, route

ROOT = inputs.HERE
FULL = ("rfirst", "rsecond", "rthird")
SHORT = ("rlifea", "rlifeb")
ARCHIVE = ROOT / "runs.tar.gz"

# The SQL generator also imports engine/horizon.py.
spec = importlib.util.spec_from_file_location("connection_test", inputs.OLD / "horizon.py")
life = importlib.util.module_from_spec(spec)
spec.loader.exec_module(life)


def manifest():
    sql = inputs.queries()
    require(inputs.frozen(sql) == (ROOT / "inputs.json").read_bytes(), "changed inputs")
    return sql


def names(sql, stages=inputs.STAGES):
    for stage, files in sql.items():
        seed, reps, builds = stages[stage]
        for file in files:
            yield f"sql/{stage}/{file}"
        for file in ("schedule.json", "complete"):
            yield f"results/{stage}/{file}"
        for i in range(reps * len(files) * len(builds)):
            yield f"results/{stage}/{i:04d}.json"


def pack(folder, dest, sql, stages=inputs.STAGES):
    """Archive only expected receipts and the hash-checked SQL."""
    with dest.open("xb") as f, gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as g:
        with tarfile.open(fileobj=g, mode="w") as archive:
            for name in sorted(names(sql, stages)):
                kind, stage, sub = name.split("/")
                body = sql[stage][sub] if kind == "sql" else (folder / name).read_bytes()
                item = tarfile.TarInfo(name)
                item.size = len(body)
                archive.addfile(item, io.BytesIO(body))


def unpack(src, folder, sql, stages=inputs.STAGES):
    expected = set(names(sql, stages))
    with tarfile.open(src, "r:gz") as archive:
        for item in archive:
            require(item.isfile() and item.name in expected, item.name)
            require(0 < item.size <= 2**21, item.name)
            expected.remove(item.name)
            dest = folder / item.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as f:
                f.write(archive.extractfile(item).read())
    require(not expected, "missing files in archive")


def queue(folder, sql, stage, stages=inputs.STAGES, *, extra_patches=None):
    root = folder / "results" / stage
    body = (root / "schedule.json").read_bytes()
    require((root / "complete").read_text().strip() == digest(body), stage)
    s = json.loads(body)
    seed, reps, builds = stages[stage]
    expected = run_signal.schedule(sql, builds, seed, reps)
    require((stage, seed, reps, builds, expected) ==
            tuple(s[k] for k in ("stage", "seed", "reps", "builds", "queue")), stage)
    require(set(s["binaries"]) == set(builds), stage)
    require(set(s["patches"]) == set(builds) | {"project"}, stage)
    for build in builds:
        body = (extra_patches[build] if extra_patches and build in extra_patches
                else patches.patch(build).read_bytes())
        require(digest(body) == s["patches"][build], build)
    require(s["sql"] == {k: digest(v) for k, v in sql.items()}, stage)
    for k, body in sql.items():
        require((folder / "sql" / stage / k).read_bytes() == body, (stage, k))
    return s


def receipt(r, s, i, sql, *, extra_rules=()):
    job = s["queue"][i]
    c, arm, b, rep = job
    require(r["stage"] == s["stage"] and r["index"] == i, job)
    require([r[k] for k in ("case", "arm", "build", "rep")] == job, job)
    require(r["postgres"] == trial.PG_REV and r["workbench"] == trial.WB_REV, job)
    require(r["binary_sha"] == s["binaries"][b], job)
    wb = r["wb"]
    require(wb["status"] == "passed" and wb["exit_code"] == 0 and
            wb["workload_spec"] == "sql/bt", job)
    file = c + "-" + arm + ".sql"
    ver = int(re.search(rb"EXECUTE bt_probe\('[^']+', (\d+)\)", sql[file])[1])
    require(r["result"] == {"pins": 0, "keys": [[1, "7", ver, "x"], [1, "8", 8, "x"]]}, job)
    require(r["source_sha"] == s["sql"][file], job)
    if s["stage"] == "rcheck":
        return
    steps = r["catalog"]["steps"]
    require(steps["readstate"]["writer"] and not r["catalog"]["events"], job)
    selector = b in patches.PARENTS or b in extra_rules
    for key in ("hot", "cold"):
        plan = r["plans"][key]["Plan"]
        require(("Route" in plan) == selector, job)
        if key == "cold" or not selector:
            require(route(plan) == "U", job)
        else:
            route(plan)  # also checks which child actually ran


def check(folder, out, sql):
    actual = audit_runs.inspect(folder, out)
    require(actual == 1148, actual)
    safety.check(folder, out, extra_checks=("rcheck",))
    for stage in inputs.STAGES:
        s = queue(folder, sql[stage], stage)
        for i, job in enumerate(s["queue"]):
            p = folder / "results" / stage / f"{i:04d}.json"
            r = json.loads(p.read_bytes())
            receipt(r, s, i, sql[stage])
            yield stage, job, r
