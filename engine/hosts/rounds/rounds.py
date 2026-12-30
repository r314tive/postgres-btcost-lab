"""Copy each completed schedule from a running Linux experiment. See README.md."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import re
import sys

WORK = Path("/tmp/bt")
STUDIES = {"main":"","entries":"v","cutoffs":"j","layouts":"g"}


def require(ok,why):
    if not ok:
        raise ValueError(why)


def rounds(code):
    return [code+i for i in ("check",*"123456")]


def names(stage):
    common = {"machine.json","binaries.json","files.json"}
    if stage in rounds(""):
        return common | {"pgbench.json","wall_ns.json","t"+stage+".tar.gz","y"+stage+".tar.gz"}
    return common | {"runs.tar.gz","clock.json"}


def digest(data):
    return sha256(data).hexdigest()


def read(folder,stage):
    require(folder.is_dir() and not folder.is_symlink(),"need a directory for "+stage)
    require({p.name for p in folder.iterdir()}==names(stage),"incomplete or extra files in "+stage)
    data = {}
    for key in names(stage):
        path = folder/key
        require(not path.is_symlink() and path.is_file() and 0<path.stat().st_size<=32*1024**2,
                str(path))
        data[key] = path.read_bytes()
    expected = {k:digest(b) for k,b in data.items() if k!="files.json"}
    require(json.loads(data["files.json"])==expected,"file hashes for "+stage)
    bins = json.loads(data["binaries.json"])
    require(isinstance(bins,dict) and len(bins)==10 and
            all(isinstance(v,str) and re.fullmatch("[0-9a-f]{64}",v) for v in bins.values()),
            "unexpected program list")
    if "clock.json" in data:
        clock = json.loads(data["clock.json"])
        require(isinstance(clock,dict) and clock.get("stage")==stage and
                isinstance(clock.get("source"),str),"wrong schedule")
    else:
        wall = json.loads(data["wall_ns.json"])
        require(isinstance(wall,dict) and set(wall)=={"t"+stage,"y"+stage,"pgbench"},"wrong schedule")
    return data


def setup(data):
    return data["machine.json"],data["binaries.json"],json.loads(data.get("clock.json",b"{}")).get("source")


def sync(folder):
    fd = os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def copy(data,out,stage):
    target = out/stage
    with TemporaryDirectory(dir=out.parent,prefix=".bt-copy-") as work:
        temp = Path(work)/stage
        temp.mkdir(mode=0o700)
        for key,b in data.items():
            with (temp/key).open("xb") as f:
                f.write(b)
                f.flush()
                os.fsync(f.fileno())
        sync(temp)
        require(data==read(temp,stage),"copy differs")
        require(not target.exists() and not target.is_symlink(),"existing output")
        temp.rename(target)
        sync(out)
        sync(temp.parent)
    require(data==read(target,stage),"installed copy differs")


def check(out,code,verbose=True):
    require(out.is_dir() and not out.is_symlink(),"need the saved directory")
    stages = rounds(code)
    present = {p.name for p in out.iterdir()}
    require(present==set(stages[:len(present)]),"unexpected or missing schedule")
    previous = None
    for stage in stages[:len(present)]:
        data = read(out/stage,stage)
        require(previous is None or setup(data)==previous,"changed setup")
        previous = setup(data)
        if verbose:
            print(digest(data["files.json"]),stage,flush=True)
    require(len(present)==len(stages),f"incomplete series, checked {len(present)} of {len(stages)}")


def marker(line,code):
    if code:
        pattern = code.encode()+rb"(?:check|[1-6])"
        m = re.match(rb"^("+pattern+rb") verified [1-9]\d* clusters,",line)
    else:
        m = re.fullmatch(rb"Saved round (check|[1-6])",line.rstrip())
    return m[1].decode("ascii") if m else None


def echo(line):
    sys.stdout.buffer.write(line)
    sys.stdout.buffer.flush()


def capture(lines,out,code,root):
    require(not out.resolve().is_relative_to(root.resolve()),"choose a persistent directory outside /tmp/bt")
    out.mkdir(mode=0o700)
    sync(out.parent)
    pending = rounds(code)
    first = None
    for line in lines:
        echo(line)
        stage = marker(line,code)
        if stage is None:
            continue
        # --finish starts from the control copied into full/samples.
        todo = ["check","1"] if stage=="1" and pending and pending[0]=="check" else [stage]
        for key in todo:
            require(pending and pending[0]==key,"unexpected schedule "+key)
            folder = code or ("test" if stage=="check" else "full")
            source = root/folder/"samples"
            data = read(source/key,key)
            require(first is None or setup(data)==setup(first),"changed setup")
            if key=="1":
                require(first==read(source/"check","check"),"different control")
            copy(data,out,key)
            if first is None:
                first = data
            pending.pop(0)
            print("Copied",key,digest(data["files.json"]),file=sys.stderr,flush=True)
    check(out,code,False)


def main():
    cli = ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument("folder",type=Path)
    cli.add_argument("--study",choices=STUDIES,default="main")
    cli.add_argument("--check",action="store_true",help="verify saved copies offline")
    args = cli.parse_args()
    code = STUDIES[args.study]
    if args.check:
        check(args.folder,code)
    else:
        try:
            require(sys.platform=="linux" and os.geteuid()!=0,"capture as the Linux user running the test")
            os.umask(0o077)
            capture(sys.stdin.buffer,args.folder,code,WORK)
        except (ValueError,OSError) as exc:
            # Keep draining the producer even if the backup disk fills up.
            print("Copy failed.",exc,file=sys.stderr,flush=True)
            for line in sys.stdin.buffer:
                echo(line)
            return 1
    print("Checked the files for the control and six schedules. Use the experiment reader for the results.")
    return 0


if __name__=="__main__":
    try:
        sys.exit(main())
    except (ValueError,OSError) as e:
        sys.exit(str(e))
