"""Run the frozen independent workloads on the same disposable lab host."""
import fcntl
import json
from pathlib import Path

from batch import execute, jobs, ARMS
from trial import LAB, VAR, sha, require

if __name__ == "__main__":
    lock = (LAB / "batch.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    spec = json.loads((LAB / "holdout.json").read_bytes())
    for name in ("trial.py","batch.py","patches/bridge.patch","patches/seen.patch"):
        require(spec["hashes"][name] == sha((LAB / name).read_bytes()), name)
    require(spec["hashes"]["../snapshot/project.patch"] == sha((LAB / "patches/project.patch").read_bytes()), "project")
    for v, digest in spec["binaries"].items():
        require(sha((VAR / v / "bin/postgres").read_bytes()) == digest, v)
    for i, stage in enumerate(("newfirst", "newsteady", "newprior7", "newprior8")):
        builds = spec["stages"][stage]["builds"]
        queue = jobs(sorted(spec["fixtures"]), ARMS, builds, 1, spec["seed"]+i)
        execute(stage, queue, stage)
