"""Write a portable, offline view of the measured pairs. Python 3.9+."""
from pathlib import Path
import argparse
import json

from mix import BUILDS, PAIR, inputs, require, verify


def render():
    data = inputs()
    verify(data)
    rows = [[key, h, [[cost[q][v] for q in PAIR] for v in BUILDS]]
            for key, (cost, h) in data.items() if "hot" in cost]
    context = json.dumps([BUILDS, rows], separators=(",", ":"))
    shell = Path(__file__).with_name("view.template.html").read_text(encoding="utf-8")
    require(shell.count("@PAIRS@") == 1 and "<" not in context, "bad template or data")
    return shell.replace("@PAIRS@", context).encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    out = Path(__file__).with_name("mix.html")
    body = render()
    if args.verify:
        require(out.read_bytes() == body, "regenerate mix.html")
    else:
        out.write_bytes(body)
    print("OK", out.name, len(body), "bytes")
