"""Verify one stored trial offline or replay it in a fresh Linux home."""
import argparse
import ast
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
UPSTREAM = "9a96fa1fb5bb237355a81ae9580365c4193bb0fe"
FILES = {
    "compile.sh": "5cc34c4ff9301c072bf69bea3571a34b63cec8038b3ba5f3cfb4801c25319eb0",
    "guest.py": "bb8d80f93f5bee7ed770cb19a90b0f8cdc339ef0ac6f15ae780c1f3d81039a58",
    "wide_sweep.py": "a367f629de2345f48a2fa5414d039ad2a90faeba1f5361d8ba226440bd0f46c5",
    "versions_sweep.py": "3ee3adb7754b3e75bdb159b7d32f89563a4d098e9857137a9b1e1de12869226d",
    "protocol.py": "ec5aa8fd6e7899ccb81e1a2042cf083dff200b99d5d37ff896dd30768af51e75",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def checked_file(name, expected):
    data = (ROOT / name).read_bytes()
    require(digest(data) == expected, f"SHA-256 mismatch: {name}")
    return data


def definitions(files, filename):
    # Only load code whose digest was pinned above.
    ns = {"__name__": filename, "__file__": str(ROOT / filename)}
    exec(compile(files[filename], filename, "exec"), ns)
    return ns


def prepare(path, expected=None):
    raw = path.read_bytes()
    require(expected is None or digest(raw) == expected.lower(), "record SHA-256 mismatch")
    rec = json.loads(gzip.decompress(raw))
    order = rec["order"]
    require(rec["block"] in (8, 32) and type(rec["block"]) is int, "invalid block")
    require(isinstance(order, list) and all(re.fullmatch("[a-z][a-z0-9_]{0,30}", v)
            for v in order), "invalid version name")
    require(len(order) == len(set(order)) and set(order) == set(rec["patches"])
            == set(rec["plans"]), "inconsistent version list")
    require(rec["patches"].get("base") == UPSTREAM[:12], "base mismatch")
    files = {f: checked_file(f, h) for f, h in FILES.items()}
    for v in order:
        if v != "base":
            files[v + ".patch"] = checked_file(v + ".patch", rec["patches"][v])
    # Reuse the exact splitter without executing guest.py's top-level server code.
    tree = ast.parse(files["guest.py"])
    tree.body = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "pieces"]
    scope = {k: definitions(files, k + "_sweep.py")["render"] for k in ("versions", "wide")}
    exec(compile(tree, "guest.py", "exec"), scope)
    setup, probe = scope["pieces"](rec["params"])
    require((setup, probe) == (rec["setup"], rec["probe"]), "generated SQL differs from record")
    names = re.findall(r"^\\echo CASE (\w+)$", probe, flags=re.M)
    require(names and len(set(names)) == len(names)
            and all(set(rec["plans"][v]) == set(names) for v in order), "CASE mismatch")
    job = dict(block=rec["block"], params=rec["params"], versions=order)
    score = definitions(files, "protocol.py")["score"]
    summary = path.parent.parent / "summaries" / path.stem
    if summary.is_file():
        s = json.loads(summary.read_bytes())
        require(all(s[k] == rec[k] for k in ("block", "params", "order", "patches"))
                and s["scores"] == score(rec), "summary mismatch")
    return job, rec, files, score, digest(raw)


def materialize(home, files):
    # Only the disposable copy needs a local tar path, replay deadline and
    # explicit database role. Keep all query and measurement logic unchanged.
    for name, body in files.items():
        if name == "compile.sh":
            body = body.replace(b"tar xf /tmp/pg.tar", b'tar xf "$HOME/pg.tar"')
        elif name == "guest.py":
            body = body.replace(b"DEAD=1798462620", b"DEAD=time.time()+1800")
            body = body.replace(b"['initdb','-D'", b"['initdb','-U','lab','-D'")
            compile(body, name, "exec")
        (home / name).write_bytes(body)


def replay(repo, job, files):
    require(sys.platform.startswith("linux") and os.geteuid() != 0,
            "run on Linux as a non-root user")
    repo = repo.resolve(strict=True)
    home = Path(tempfile.mkdtemp(prefix="bt-replay-", dir="/tmp"))
    build = home / ("b" + str(job["block"]))
    env = {"HOME": str(home), "PATH": "/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C",
           "TMPDIR": str(home), "GIT_NO_REPLACE_OBJECTS": "1"}

    def run(*cmd, **kwargs):
        return subprocess.run(cmd, check=True, cwd=home, env=env, **kwargs)

    try:
        materialize(home, files)
        git = ["git", "-C", str(repo)]
        revision = run(*git, "rev-parse", "--verify", UPSTREAM + "^{commit}",
                       stdout=subprocess.PIPE).stdout.decode().strip()
        require(revision == UPSTREAM, "upstream mismatch")
        run(*git, "archive", "--format=tar", "--output=" + str(home / "pg.tar"), revision)
        run("bash", "compile.sh", str(job["block"]))
        for binary in ("postgres", "initdb", "pg_ctl", "createdb", "psql", "dropdb"):
            require(os.access(build / "inst/bin" / binary, os.X_OK), "missing " + binary)
        result = run(sys.executable, "-B", "guest.py", input=json.dumps(job).encode(),
                     stdout=subprocess.PIPE)
        return base64.b64decode(result.stdout.strip(), validate=True)
    finally:
        # guest.py normally stops its own cluster in a finally block.
        if (build / "data/postmaster.pid").exists():
            print(f"Retained {home}: check the private cluster before cleanup.", file=sys.stderr)
        else:
            shutil.rmtree(home)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--sha256", help="expected SHA-256 of the .json.gz file")
    parser.add_argument("--repo", type=Path, help="local PostgreSQL Git repository to replay")
    parser.add_argument("--out", type=Path, help="new .json.gz destination")
    args = parser.parse_args()
    if bool(args.repo) != bool(args.out):
        parser.error("supply both --repo and --out to run, or neither to check offline")
    job, old, files, score, signature = prepare(args.record, args.sha256)
    print("record SHA-256", signature)
    print("job", json.dumps(job, sort_keys=True), flush=True)
    if not args.repo:
        print("Offline checks passed. No source tree or cluster used.")
        return
    require(not args.out.exists(), "output already exists")
    raw = replay(args.repo, job, files)
    new = json.loads(gzip.decompress(raw))
    for key in ("params", "block", "order", "patches", "setup", "probe", "pin"):
        require(old[key] == new[key], f"replay mismatch: {key}")
    require(all(set(new["plans"][v]) == set(old["plans"][v]) for v in job["versions"]),
            "unexpected replay cases")
    before, after = score(old), score(new)
    with args.out.open("xb") as f:
        f.write(raw)
    print("replay SHA-256", digest(raw))
    print("same physical summary:", old["physical"] == new["physical"])
    print("same statistics:", old["stats"] == new["stats"])
    print("case version | original path blocks cost | replay path blocks cost | valid before after")
    for name in before:
        for version in job["versions"]:
            a, b = before[name][version], after[name][version]
            print(name, version, "|", a["path"], a["b"], a["cost"], "|",
                  b["path"], b["b"], b["cost"], "|", a["valid"], b["valid"])


if __name__ == "__main__":
    main()
