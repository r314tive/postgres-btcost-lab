"""Package an already checked /tmp/bt build for a compatible Ubuntu machine."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import io
import json
import os
import shutil
import stat
import sys
import tarfile

HERE = Path(__file__).resolve().parent
WORK = Path("/tmp/bt")
PG = WORK/"r/b8/inst"
RUN = WORK/"h"


def require(ok,why):
    if not ok:
        raise ValueError(why)


def files(root):
    return {f.relative_to(root).as_posix():f for f in root.rglob("*") if f.is_file()}


def code(p):
    return sha256(p.read_bytes()).hexdigest()


def contents(root):
    # All variants come from the same installation. Keep one copy of
    # everything except postgres. Materialize the local library links.
    values = {}
    for part in ("bin","lib","share"):
        for rel,p in files(root/part).items():
            require(root.resolve() in p.resolve().parents,"external library link")
            values[part+"/"+rel] = (code(p),bool(p.stat().st_mode & stat.S_IXUSR))
    return values


def copy_item(src,target):
    if src.is_dir():
        shutil.copytree(src,target)
    else:
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,target)
        target.chmod(0o755 if src.stat().st_mode & stat.S_IXUSR else 0o644)


def gather(dest,kit,go,bins,servers):
    for line in (kit/"SHA256SUMS").read_text(encoding="utf-8").splitlines():
        h,name = line.split("  ",1)
        p = kit/name
        require(kit in p.resolve().parents and code(p)==h,name)
        copy_item(p,dest/"source"/name)
    copy_item(kit/"SHA256SUMS",dest/"source/SHA256SUMS")
    runtime = dest/"runtime"
    for name in ("bin","lib","share"):
        copy_item(PG/name,runtime/"pg"/name)
    common = contents(PG)
    require(contents(runtime/"pg")==common,"copy of native install")
    for server in servers:
        path = RUN/"b8/variants"/server
        actual = contents(path)
        require(actual==dict(common,**{"bin/postgres":(bins[server],True)}),server)
        copy_item(path/"bin/postgres",runtime/"backends"/server)

    for name in ("scripts","workloads","profiles","sql","configs","topologies",
                 ".env.example","Makefile","go.mod","README.md","NOTICE","LICENSE","third_party"):
        p = RUN/"wb"/name
        if p.exists():
            copy_item(p,runtime/"wb"/name)
    for name in ("LICENSE","NOTICE"):
        require((runtime/"wb"/name).is_file(),"Workbench notice")
    for name in ("LICENSE","PATENTS"):
        copy_item(go/name,dest/"go"/name)
    for name in ("pgworkbench","lab/driver.py","lab/trial.py","lab/run_signal.py",
                 "lab/patches","lab/conf/place","lab/conf/rotate","lab/conf/wire.c"):
        copy_item(RUN/name,runtime/name)
    for name in ("bench.py","README.md","pack.py"):
        copy_item(HERE/name,dest/name)
    (dest/"programs.json").write_text(json.dumps(bins,sort_keys=True,indent=1)+"\n")
    items = files(dest)
    for key,p in items.items():
        require(not p.is_symlink() and "\n" not in key and "\\" not in key,key)
    (dest/"SHA256SUMS").write_text("".join(f"{code(items[k])}  {k}\n" for k in sorted(items)))


def archive(root,out):
    items = files(root)
    with out.open("xb") as f, gzip.GzipFile(filename="",fileobj=f,mode="wb",mtime=0) as z:
        with tarfile.open(fileobj=z,mode="w",format=tarfile.PAX_FORMAT) as tar:
            for name,p in sorted(items.items()):
                b = p.read_bytes()
                m = tarfile.TarInfo("btcost-ready/"+name)
                m.size = len(b)
                m.mode = 0o755 if p.stat().st_mode & stat.S_IXUSR else 0o644
                tar.addfile(m,io.BytesIO(b))
    with tarfile.open(out) as tar:
        for m in tar:
            require(m.isfile() and m.name.startswith("btcost-ready/"),m.name)
            p = items.pop(m.name[len("btcost-ready/"):])
            require(tar.extractfile(m).read()==p.read_bytes(),m.name)
    require(not items,"incomplete archive")
    print(out.stat().st_size,"bytes",code(out),out.name)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path,help="unpacked, trusted btcost-linux directory")
    cli.add_argument("go",type=Path,help="the Go tree used to build Workbench")
    cli.add_argument("output",type=Path,help="unused path for btcost-ready.tar.gz")
    args = cli.parse_args()
    require(__debug__ and sys.platform=="linux" and os.geteuid()!=0,"unprivileged Linux only")
    kit = args.source.resolve()
    sys.path.insert(0,str(kit/"engine/hosts"))
    import readback
    import run
    require(PG.resolve()==PG and RUN.resolve()==RUN,"need a build at /tmp/bt")
    saved = readback.read(RUN/"samples/check")
    require(saved.bins==run.binaries(RUN),"the checked programs changed")
    with TemporaryDirectory() as work:
        root = Path(work)
        gather(root,kit,args.go,saved.bins,run.w.SERVERS)
        archive(root,args.output)


if __name__=="__main__":
    main()
