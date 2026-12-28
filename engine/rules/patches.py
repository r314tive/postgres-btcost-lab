"""Add the same batch allocator to the three existing decision rules."""
from pathlib import Path
import difflib
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent
OLD = ROOT.parent / "confidence"
if str(OLD) not in sys.path:
    sys.path.insert(1, str(OLD))
from pool import bt, head, batch, pool

PARENTS = {"kplus": "kcache", "kfixed": "ksmall", "klinear": "kline"}
HEADERS = {"kplus": "model.h", "kfixed": "simple.h", "klinear": "linear.h"}

def patch(name):
    folder = ROOT if name in ("kfixed", "klinear") else OLD
    return folder / "patches" / (name + ".patch")

def check_headers(texts):
    common = set()
    for name, body in texts.items():
        rule = (OLD / HEADERS[name]).read_bytes()
        assert body.count(rule) == 1, name
        common.add(body.replace(rule, b"/* decision rule */\n"))
    assert len(common) == 1, "code outside the decision rule changed"

def generate(src):
    nodes = {}
    with tarfile.open(src) as tar:
        for name, parent in PARENTS.items():
            origin = patch(parent)
            files = [line[6:] for line in origin.read_text().splitlines() if line.startswith("--- a/")]
            files = list(dict.fromkeys(files + [head, bt, batch]))
            sources = {f: tar.extractfile(f).read().decode() for f in files}
            with tempfile.TemporaryDirectory() as t:
                d = Path(t)
                def reset():
                    for f in files:
                        (d/f).parent.mkdir(exist_ok=True, parents=True)
                        (d/f).write_bytes(sources[f].encode())
                def apply(p):
                    subprocess.run(["git","-c","core.autocrlf=false","apply","--whitespace=nowarn",str(p)],
                                   cwd=d, check=True)
                reset()
                apply(origin)
                changed = {f:(d/f).read_bytes().decode() for f in files}
                pool(changed)
                diff = "".join("".join(difflib.unified_diff(
                    sources[f].splitlines(True), changed[f].splitlines(True),
                    "a/"+f,"b/"+f)) for f in files).encode()
                dst = patch(name)
                dst.parent.mkdir(exist_ok=True,parents=True)
                if dst.exists():
                    assert dst.read_bytes() == diff, name
                else:
                    dst.write_bytes(diff)
                reset()
                apply(dst)
                for f in files:
                    assert (d/f).read_bytes() == changed[f].encode(), f
                nodes[name] = b"".join((d/f).read_bytes() for f in sorted(files))
                print(name,len(diff))
    check_headers(nodes)

if __name__ == "__main__":
    generate(sys.argv[1])
