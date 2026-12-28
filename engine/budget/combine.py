"""Verify the standalone ten-byte patch against the pinned source."""
from pathlib import Path
import tempfile
import sys
import variants as v

def check(src):
    baseline,compact=v.inputs(src)
    desired=v.variant(baseline,compact,"ten")
    pristine={k:(Path(src)/k).read_bytes().replace(b"\r\n",b"\n").decode() for k in baseline}
    patch=v.render(pristine,desired)
    path=v.HERE/"ten-on-postgres.patch"
    if not path.exists():
        path.write_bytes(patch)
    if path.read_bytes()!=patch:
        raise ValueError("standalone patch differs")
    with tempfile.TemporaryDirectory() as name:
        d=Path(name)
        for k,b in pristine.items():
            (d/k).parent.mkdir(exist_ok=True,parents=True)
            (d/k).write_bytes(b.encode())
        v.apply(d,path)
        for k,b in desired.items():
            if (d/k).read_bytes()!=b.encode():
                raise ValueError(k)
    print("Combined ten-byte patch matches",v.sha256(patch).hexdigest())

if __name__=="__main__":
    check(Path(sys.argv[1]))
