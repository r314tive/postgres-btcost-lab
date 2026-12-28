"""Pack the measured points into a self-contained HTML file."""
from argparse import ArgumentParser
import csv
import json
from pathlib import Path

import inputs
from evidence import require
from measure import BUILDS, CONTRASTS
from mixcheck import fees

HERE = inputs.HERE


def dataset(folder):
    def read(name):
        with (folder / (name + ".csv")).open(newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def key(row):
        return "/".join(row[k] for k in ("mode", "pct", "key", "calls") if k in row)

    points = {}
    for kind in ("warm", "short"):
        for r in read(kind + "-cases"):
            point = points.setdefault(kind + "/" + key(r), {"t": {}, "d": {}})
            case = point["t"].setdefault(r["case"], {})
            require(r["build"] not in case, "duplicate build")
            case[r["build"]] = float(r["on_us"])
        for r in read(kind + "-diff"):
            point = points[kind + "/" + key(r)]
            pair = r["baseline"] + "/" + r["build"]
            require(pair not in point["d"], "duplicate contrast")
            point["d"][pair] = [float(r[s]) for s in (
                "baseline_us", "tested_us", "gain_pct", "low", "high")]
    require(len(points) == 40, "missing condition")
    for condition, p in points.items():
        require(len(p["t"]) == (30 if condition.startswith("warm/") else 10), condition)
        require(all(set(v) == set(BUILDS) for v in p["t"].values()), condition)
        require(set(p["d"]) == {a + "/" + b for a, b in CONTRASTS}, condition)
    return points


def render(directories):
    data = dict(runs=[dataset(d / "tables") for d in directories],
                fees={b:float(x) for b, x in fees().items()},
                pairs=CONTRASTS)
    body = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
    template = (HERE / "compare.template.html").read_bytes()
    require(template.count(b"@OBSERVATIONS@") == 1 and b"<" not in body, "page data")
    return template.replace(b"@OBSERVATIONS@", body)


if __name__ == "__main__":
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    roots = [HERE]
    if (HERE / "repeat/tables").is_dir():
        roots.append(HERE / "repeat")
    target = HERE / "compare.html"
    raw = render(roots)
    if args.verify:
        require(target.read_bytes() == raw, "regenerate compare.html")
    else:
        target.write_bytes(raw)
    print("OK", len(roots), "runs × 40 conditions × 10 contrasts")
