"""Materialize paired first probes and a prespecified out-of-sample generator."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import matrix
from snapshot import versions_sweep


def first(sql):
    marker = b"\\g /dev/null\n"
    if sql.count(marker) != 6:
        raise ValueError("expected six suppressed executions")
    return sql.replace(marker, b"")


def save(files, destination):
    destination.mkdir(parents=True, exist_ok=False)
    sums = []
    for name, body in sorted(files.items()):
        (destination / name).write_bytes(body)
        sums.append(hashlib.sha256(body).hexdigest()+"  "+name+"\n")
    (destination / "SHA256SUMS").write_bytes("".join(sums).encode("ascii"))


def key(p):
    return tuple(p[f] for f in ("n", "updates", "padding", "bloat", "include", "rpc", "mode"))


def generate(seed, count=12):
    """Balanced factorial test of 12 new fixtures near and beyond one-leaf capacity."""
    history = set()
    for f in (ROOT / "snapshot/summaries").glob("t*.json"):
        p = json.loads(f.read_bytes())["params"]
        if p["family"] == "versions":
            history.add(key(p))
    rng = random.Random(seed)
    spec = {}
    for i in range(count):
        while True:
            lo, hi = [(90, 490), (750, 1150), (1151, 1420), (1600, 3300)][i % 4]
            # Preserve the original draw sequence. The frozen SQL renderer accepts n <= 2000.
            p = dict(family="versions", n=min(2000, rng.randint(80, 2600)), updates=rng.randint(lo, hi),
                     padding=rng.choice([0, 2400, 12000]), bloat=rng.choice([0, 3000, 17000]),
                     include=i % 3 == 2, mode="custom" if (i // 2 + i) % 2 else "generic",
                     rpc=rng.choice([1.1, 4]))
            if key(p) not in history:
                history.add(key(p))
                break
        spec["h%02d" % i] = p
    return spec


def expand(spec):
    files = {}
    for case, p in spec.items():
        for arm, horizon in (("released-analyze", "dirty"), ("released-vacuum", "clean"),
                             ("pinned-vacuum", "held"), ("pinned-analyze", "held")):
            sql = versions_sweep.render(dict(p, horizon=horizon)).encode()
            if arm == "pinned-analyze":
                vacuum = matrix.VACUUM.encode()
                a, b = sql.rsplit(vacuum, 1)
                sql = a + matrix.ANALYZE.encode() + b
            files[f"{case}-{arm}.sql"] = sql
    return files


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("target", type=Path)
    cli.add_argument("--seed", type=int)
    args = cli.parse_args()
    if args.seed is None:
        files = matrix.build()
        save(files, args.target / "cases")
        save({k: first(v) for k, v in files.items()}, args.target / "first")
    else:
        fixtures = generate(args.seed)
        files = expand(fixtures)
        save(files, args.target / "newcases")
        save({k: first(v) for k, v in files.items()}, args.target / "newfirst")
        (args.target / "holdout.json").write_bytes((json.dumps(
            dict(seed=args.seed, fixtures=fixtures), indent=2, sort_keys=True)+"\n").encode())
    print(len(files), "matched SQL pairs")
