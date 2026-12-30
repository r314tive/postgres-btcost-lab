"""Pack the three optional experiments and the source kit for a Linux machine."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
HOSTS = HERE.parent/"hosts"
FILES = (HOSTS/"btcost-linux.tar.gz",HERE/"probe.py",HERE/"analyze_column.py",
         HERE/"check_matches.py",HERE/"check_limit.py",HOSTS/"processor.py",
         HERE/"heap_order.py",HERE/"check_heap.py")
EXPECTED = "7eb215963527b3f074a865b49d37730ebbdbc1b4b675b65a95bc856de907ee05"


def build():
    buf = BytesIO()
    hashes = {}
    with ZipFile(buf,"w") as archive:
        def add(name,data):
            item = ZipInfo(name)
            item.create_system = 0
            item.external_attr = 0o600<<16
            archive.writestr(item,data)
        for file in FILES:
            data = file.read_bytes()
            hashes[file.name] = sha256(data).hexdigest()
            add(file.name,data)
        add("SHA256SUMS","".join(hashes[k]+"  "+k+"\n" for k in sorted(hashes)).encode())
    raw = buf.getvalue()
    if sha256(raw).hexdigest()!=EXPECTED:
        raise ValueError("different source files or ZIP encoding")
    return raw


def main():
    cli = ArgumentParser(description=__doc__,allow_abbrev=False)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out",type=Path,help="create a new ZIP")
    mode.add_argument("--check",type=Path,help="compare an existing ZIP with the sources")
    args = cli.parse_args()
    raw = build()
    path = args.out or args.check
    if args.out:
        with path.open("xb") as f:
            f.write(raw)
    if path.stat().st_size!=len(raw) or path.read_bytes()!=raw:
        raise ValueError("different ZIP")
    print(EXPECTED+"  "+str(path))


if __name__=="__main__":
    main()
