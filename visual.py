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


def plans():
    """Use exactly the payload of the original, checksummed page."""
    base = Path(__file__).resolve().parent
    original = (base / "snapshot/notes/explorer.html").read_bytes()
    marker = b'<script type="application/json" id="payload">'
    require(original.count(marker) == 1, "plan data missing")
    body = original.split(marker)[1].split(b"</script>")[0]
    data = json.loads(body)
    require(len(data["rows"]) == 919 and len(data["meta"]) == 365, "wrong sample")
    template = (base / "plans.template.html").read_bytes()
    require(template.count(b"@PLANS@") == 1 and b"<" not in body, "bad template or data")
    return template.replace(b"@PLANS@", body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    for name, body in (("mix.html", render()), ("plans.html", plans())):
        out = Path(__file__).with_name(name)
        if args.verify:
            require(out.read_bytes() == body, "regenerate " + name)
        else:
            out.write_bytes(body)
        print("OK", out.name, len(body), "bytes")
