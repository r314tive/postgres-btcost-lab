"""Freeze the unseen fixture population and prospective comparisons before running them."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import secrets

import design
from observe import generate as observed
from trial import require

HERE = Path(__file__).resolve().parent
STAGES = {
    "newfirst": dict(mode="first", builds=["project", "bridge", "seen"]),
    "newsteady": dict(mode="steady", builds=["project", "bridge"]),
    "newprior7": dict(mode="prior7", builds=["project", "seen"]),
    "newprior8": dict(mode="prior8", builds=["project", "seen"]),
}


def recipe():
    return {f: sha256((HERE / f).read_bytes()).hexdigest() for f in (
        "patches/bridge.patch", "patches/seen.patch", "../snapshot/project.patch",
        "design.py", "seen_design.py", "../snapshot/versions_sweep.py", "batch.py", "trial.py")}


def materialize(data, dest):
    require(data["stages"] == STAGES and data["hashes"] == recipe(), "recipe changed")
    require(data["fixtures"] == design.generate(data["seed"]), "fixture changed")
    files = design.expand(data["fixtures"])
    for stage, cfg in STAGES.items():
        kind = cfg["mode"]
        if kind == "first":
            inputs = {k: design.first(b) for k,b in files.items()}
        elif kind == "steady":
            inputs = files
        else:
            inputs = observed(files,kind=="prior7")
        design.save(inputs, dest / stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--binaries", type=Path, help="directory containing freshly built variants")
    parser.add_argument("--manifest", type=Path, required=True)
    opt = parser.parse_args()
    if opt.binaries:
        if opt.manifest.exists():
            raise SystemExit("use the existing freeze or a new file")
        seed = secrets.randbits(48)
        binary = {v: sha256((opt.binaries / v / "bin/postgres").read_bytes()).hexdigest()
                  for v in ("project", "bridge", "seen")}
        data = dict(seed=seed, fixtures=design.generate(seed), stages=STAGES,
                    hashes=recipe(), binaries=binary)
        with opt.manifest.open("xb") as f:
            f.write((json.dumps(data, sort_keys=True, indent=2)+"\n").encode())
    data = json.loads(opt.manifest.read_bytes())
    materialize(data, opt.target)
    print("Frozen", sha256(opt.manifest.read_bytes()).hexdigest(), len(data["fixtures"]), "new fixtures")


if __name__ == "__main__":
    main()
