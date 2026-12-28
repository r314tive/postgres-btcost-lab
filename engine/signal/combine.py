"""Assemble the entire tested compact change for the pinned, unmodified PostgreSQL source."""
from difflib import unified_diff
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import sys

HERE=Path(__file__).parent.resolve()
TARGETS=["src/backend/access/nbtree/nbtree.c","src/backend/utils/adt/selfuncs.c"]


def apply(d,p):
    sp.run(["git","-c","core.autocrlf=false","apply","--whitespace=nowarn",str(p)],cwd=d,check=True)


def combine(source):
    raw={p:(source/p).read_bytes() for p in TARGETS}
    with TemporaryDirectory() as name:
        d=Path(name)
        for k,b in raw.items():
            (d/k).parent.mkdir(exist_ok=True,parents=True)
            (d/k).write_bytes(b)
        apply(d,HERE.parent.parent/"snapshot/project.patch")
        apply(d,HERE/"patches/compact.patch")
        final={p:(d/p).read_bytes().replace(b"\r\n",b"\n") for p in TARGETS}
        patch="".join(line for k in TARGETS for line in unified_diff(
            raw[k].decode().splitlines(True),final[k].decode().splitlines(True),"a/"+k,"b/"+k)).encode()
        for k,b in raw.items():
            (d/k).write_bytes(b)
        (d/"all.patch").write_bytes(patch)
        apply(d,d/"all.patch")
        if not all((d/k).read_bytes()==final[k] for k in TARGETS):
            raise ValueError("combined patch differs")
        return patch


if __name__=="__main__":
    data=combine(Path(sys.argv[1]))
    p=HERE/"compact-on-postgres.patch"
    if not p.exists():
        p.write_bytes(data)
    if p.read_bytes()!=data:
        raise ValueError("stored patch differs")
    print("Combined patch verified",len(data),"bytes")
