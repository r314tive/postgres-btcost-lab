"""Carry one checked Ubuntu build and the offline reader in a Python zip application."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from zipfile import ZipFile, ZipInfo
import io
import os
import platform
import re
import subprocess as sp
import sys
import tarfile

PACKAGE = "btcost-ready.tar.gz"
FILES = ("__main__.py","keep.py","compare_runs.py",PACKAGE)


def require(ok,why):
    if not ok:
        raise ValueError(why)


def manifest(items):
    return "".join(sha256(items[k]).hexdigest()+"  "+k+"\n" for k in sorted(items)).encode()


def payload(application):
    with ZipFile(application) as z:
        require(z.namelist()==[*FILES,"SHA256SUMS"],"application files")
        parts = {k:z.read(k) for k in FILES}
        require(manifest(parts)==z.read("SHA256SUMS"),"application checksums")
        return parts


def install(data,root,only_source=False):
    # This application only uses the ordinary files produced by pack.py.
    with tarfile.open(fileobj=io.BytesIO(data),mode="r:gz") as t:
        for m in t:
            parts = m.name.split("/")
            require(m.isfile() and parts[0]=="btcost-ready" and len(parts)>1 and
                    all(re.fullmatch(r"[a-zA-Z0-9+._-]+",p) and p not in (".","..") for p in parts)
                    and m.mode in (0o644,0o755),"unexpected package member")
            if only_source and parts[1]!="source":
                continue
            dst = root.joinpath(*parts)
            dst.parent.mkdir(parents=True,exist_ok=True)
            with dst.open("xb") as f:
                f.write(t.extractfile(m).read())
            if os.name=="posix":
                dst.chmod(m.mode & 0o700)
    return root/"btcost-ready"


def build():
    parser = ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("package",type=Path,help="trusted output from pack.py")
    parser.add_argument("output",type=Path,help="new .pyz filename")
    args = parser.parse_args()
    require(args.output.suffix==".pyz","choose a .pyz filename")
    here = Path(__file__).resolve().parent
    data = {"__main__.py":Path(__file__).read_bytes(),"keep.py":(here.parent/"keep.py").read_bytes(),
            "compare_runs.py":(here/"compare_runs.py").read_bytes(),PACKAGE:args.package.read_bytes()}
    with TemporaryDirectory() as work:
        kit = install(data[PACKAGE],Path(work))
        require((kit/"bench.py").read_bytes()==(here/"bench.py").read_bytes(),"different launcher")
        from importlib.util import module_from_spec,spec_from_file_location
        def local(name,path):
            spec = spec_from_file_location(name,path)
            code = module_from_spec(spec)
            spec.loader.exec_module(code)
            return code
        local("bench",here/"bench.py").check_folder(kit)
        reader = local("keep",here.parent/"keep.py")
        require(len(dict(reader.pinned(lambda k:(kit/k).read_bytes())))==128,"Linux kit")
    with args.output.open("xb") as f:
        with ZipFile(f,"w") as z:
            for n,body in {**data,"SHA256SUMS":manifest(data)}.items():
                item = ZipInfo(n)
                item.create_system = 3
                item.external_attr = 0o100600<<16
                z.writestr(item,body)
    require(payload(args.output)==data,"application changed")
    print(sha256(args.output.read_bytes()).hexdigest()+"  "+args.output.name)


def options(argv):
    parser = ArgumentParser(description="Run the Workbench experiment or verify a saved ZIP.",
                            allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--kind",choices=("direct","guest","container","unknown"),
                      help="start fresh, controls only unless --save is given")
    mode.add_argument("--finish",action="store_true",help="continue after successful controls")
    mode.add_argument("--from-samples",type=Path,help="recover a complete run without starting a server")
    mode.add_argument("--check",type=Path,help="recheck a saved ZIP without starting a server")
    mode.add_argument("--compare",type=Path,nargs=2,metavar=("FIRST","SECOND"),
                      help="verify two saved ZIPs and write a new offline comparison page")
    parser.add_argument("--cpus",help="six available Linux CPUs for a fresh run")
    parser.add_argument("--save",type=Path,help="unused path for a results ZIP or comparison HTML")
    args = parser.parse_args(argv)
    if args.cpus is not None and not args.kind:
        parser.error("--cpus requires --kind")
    if args.check and args.save:
        parser.error("use --check alone")
    if args.compare and (not args.save or args.save.suffix.lower()!=".html"):
        parser.error("--compare requires --save with a new .html file")
    if (args.finish or args.from_samples) and not args.save:
        parser.error("provide --save for the results")
    if args.save:
        p = args.save.absolute()
        if args.kind or args.finish:
            require(not p.resolve().is_relative_to("/tmp/bt"),"save outside the test directory")
        require(not p.exists() and not p.is_symlink() and p.parent.is_dir()
                and os.access(p.parent,os.W_OK),"choose a new file in a writable directory")
    return args


def run(argv):
    args = options(argv)
    execute = args.kind or args.finish
    if execute:
        require(sys.platform=="linux" and platform.machine()=="x86_64" and os.geteuid()!=0,
                "run the test under an ordinary account on x86-64 Linux")
    parts = payload(sys.argv[0])
    with TemporaryDirectory(dir="/tmp" if execute else None,prefix="bt-kit-") as work:
        root = Path(work)
        keep = root/"keep.py"
        keep.write_bytes(parts["keep.py"])

        def call(label,*arguments):
            start = monotonic()
            cmd = [sys.executable,"-I","-B","-u","-X","utf8",*arguments]
            sp.run(cmd,check=True)
            print(f"{label} finished in {monotonic()-start:.3f} s",flush=True)

        if args.check:
            return call("Verification",keep,"--check",args.check)
        if args.compare:
            compare = root/"compare_runs.py"
            compare.write_bytes(parts["compare_runs.py"])
            return call("Comparison",compare,*args.compare,args.save)
        kit = install(parts[PACKAGE],root,only_source=not execute)
        if args.kind:
            extra = ["--cpus",args.cpus] if args.cpus is not None else []
            call("Controls",kit/"bench.py","--kind",args.kind,*extra)
            if not args.save:
                return
        if execute:
            call("Six schedules",kit/"bench.py","--finish")
        records = args.from_samples or Path("/tmp/bt/full/samples")
        call("Saving",keep,records,"--source",kit,"--save",args.save)


if __name__=="__main__":
    require(__debug__ and sys.flags.isolated and sys.version_info>=(3,10),"use Python 3.10+ and -I -B")
    os.umask(0o077)
    sys.dont_write_bytecode = True
    if Path(__file__).name=="__main__.py":
        run(sys.argv[1:])
    else:
        build()
