"""Advance a finite research plan. A stage is never allowed to overwrite an earlier observation."""
import json
from pathlib import Path
import sys
import os
import time

from trial import LAB, require, sha
from paired import CASES, ARMS, measure


def completed(stage):
    d = LAB / "results" / stage
    body = (d / "schedule.json").read_bytes()
    require((d / "complete").read_text().strip() == sha(body), "unsealed stage "+stage)
    meta = json.loads(body)
    rows = []
    for i, t in enumerate(meta["queue"]):
        r = json.loads((d / ("%04d.json" % i)).read_bytes())
        require([r[k] for k in ("case", "arm", "build", "rep")] == t, (stage, i))
        require(r["wb"]["status"] == "passed" and r["binary_sha"] == meta["binaries"][t[2]], t)
        rows.append(r)
    return rows


def compare(rows, refs, candidate, base):
    def b(row, label):
        return measure(row["plans"][label]).b
    lookup = {(r["case"],r["arm"],r["rep"]): r for r in refs if r["build"] == base}
    pairs = []
    for r in rows:
        if r["build"] != candidate:
            continue
        s = r["case"], r["arm"], r["rep"]
        ref = lookup[s]
        require(ref["source_sha"] == r["source_sha"] and ref["result"] == r["result"], s)
        for key in ("cold","hot"):
            pairs.append(dict(case=s[0],arm=s[1],rep=s[2],key=key,
                              delta=b(r,key)-b(ref,key),before=b(ref,key),after=b(r,key)))
    require(pairs and len(pairs) == 2*len(lookup), "incomplete comparison")
    return pairs


def decide(warm, initial):
    # The first four cases were selected because project lost on both keys.
    def guard(x):
        return x["case"] == CASES[-1] and x["arm"] == "released-analyze" and x["key"] == "hot"
    reps = {e["rep"] for e in warm}
    improvements = [case for case in CASES[:-1] if all(
        any(e["case"] == case and e["arm"] == "released-analyze" and e["rep"] == rep
            and e["delta"] < 0 for e in warm) for rep in reps)]
    tests = dict(improved=improvements, warm_losses=sum(e["delta"] > 0 for e in warm),
                 first_losses=sum(e["delta"] > 0 for e in initial),
                 protected=(any(map(guard, warm)) and any(map(guard, initial)) and
                            all(e["after"] <= 5 for e in warm if guard(e)) and
                            all(e["delta"] <= 0 for e in initial if guard(e))))
    tests["eligible"] = bool(improvements and not tests["warm_losses"] and
                             not tests["first_losses"] and tests["protected"])
    return tests


def run_cycle():
    from batch import execute, jobs, aa_gate
    aa_gate(completed("aa"))
    ref = completed("matrix")
    require(len(ref) == 160, "need two complete rounds")
    candidate = execute("bridge", jobs(CASES, ARMS, ["bridge"], 2, 2822), "cases")
    warm = compare(candidate, ref, "bridge", "project")
    # The first probe retains the result of the formerly suppressed execution.
    initial = execute("initial", jobs(CASES, ARMS, ["bridge","project"], 1, 2823), "first")
    first = compare(initial, initial, "bridge", "project")
    verdict = decide(warm, first)
    print("BRIDGE", json.dumps(verdict, sort_keys=True), flush=True)
    (LAB / "bridge-verdict.json").write_text(json.dumps(verdict, sort_keys=True)+"\n")


if __name__ == "__main__":
    import fcntl
    lock = (LAB / "batch.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    run_cycle()
