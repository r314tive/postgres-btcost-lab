"""Run a checked, prebuilt Workbench experiment. No installation or download."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import os
import platform
import shutil
import socket
import stat
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
WORK = Path("/tmp/bt")


def require(ok,why):
    if not ok:
        raise ValueError(why)


def hashes(root):
    require(root.is_dir() and not root.is_symlink(),"expected a regular directory")
    result = {}
    for p in root.rglob("*"):
        require(not p.is_symlink() and (p.is_dir() or p.is_file()),"unexpected link or device")
        if p.is_file():
            result[p.relative_to(root).as_posix()] = sha256(p.read_bytes()).hexdigest()
    return result


def check_folder(root):
    items = hashes(root)
    require("SHA256SUMS" in items,"missing manifest")
    del items["SHA256SUMS"]
    expected = "".join(f"{items[n]}  {n}\n" for n in sorted(items))
    require(items and expected.encode()==(root/"SHA256SUMS").read_bytes(),
            "extract an unchanged copy in a fresh directory")


def require_private(root):
    require(root==root.resolve() and root.is_dir() and root.stat().st_uid==os.geteuid()
            and stat.S_IMODE(root.stat().st_mode)==0o700,"expected a private directory")


def materialize(root,pg,runtime,servers):
    root.mkdir(mode=0o700)
    for name in ("tmp","samples","b8","b8/variants"):
        (root/name).mkdir()
    (root/"b8/inst").symlink_to(pg)
    shutil.copy2(runtime/"pgworkbench",root/"pgworkbench")
    for folder in ("lab","wb"):
        shutil.copytree(runtime/folder,root/folder)
    for server in servers:
        target = root/"b8/variants"/server
        shutil.copytree(pg,target)
        shutil.copy2(runtime/"backends"/server,target/"bin/postgres")


def main():
    cli = ArgumentParser(description=__doc__,allow_abbrev=False)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--round",choices=["check","all"],default="check",dest="which")
    mode.add_argument("--finish",action="store_true",help="use the completed controls in /tmp/bt/test")
    cli.add_argument("--kind",choices=["unknown","guest","container","direct"])
    cli.add_argument("--cpus",help="six available Linux CPUs, e.g. 0,2,4,6,8,10")
    args = cli.parse_args()
    require(__debug__ and sys.version_info>=(3,10) and sys.platform=="linux"
            and platform.machine()=="x86_64" and os.geteuid()!=0,"use unprivileged x86-64 Linux")
    os.umask(0o077)
    sys.dont_write_bytecode = True
    check_folder(HERE)
    sys.path.insert(0,str(HERE/"source/engine/hosts"))
    import machine
    import run
    import readback
    import host_report
    from compare_page import write_local

    previous = None
    if args.finish:
        require_private(WORK)
        require_private(WORK/"test")
        require(not (WORK/"full").exists(),"a full run already exists")
        previous = readback.read(WORK/"test/samples/check")
    else:
        require(not WORK.exists() and not WORK.is_symlink(),"need an unused /tmp/bt")
    mode = args.kind or (previous.host["kind"] if previous else "unknown")
    cpus = args.cpus
    if previous and cpus is None:
        cpus = ",".join(map(str,previous.host["cpus"]))
    host = machine.prepare(mode,cpus)
    expected = json.loads((HERE/"programs.json").read_bytes())
    if previous:
        require(previous.bins==expected and previous.host==host,"controls used another setup")
    with socket.socket() as test:
        test.bind(("127.0.0.1",15633))
    print("Operator label",mode,"VM or container hints",machine.hints(host),"CPUs",host["cpus"],flush=True)

    # The installed programs name this exact prefix in their library search path.
    pg = WORK/"r/b8/inst"
    runtime = HERE/"runtime"
    if not args.finish:
        WORK.mkdir(mode=0o700)
        shutil.copytree(runtime/"pg",pg)
    require_private(WORK)
    require(pg.resolve()==pg and hashes(pg)==hashes(runtime/"pg"),"changed installation")
    full = args.which=="all" or args.finish
    root = WORK/("full" if full else "test")
    materialize(root,pg,runtime,run.w.SERVERS)
    require(run.binaries(root)==expected,"programs changed")
    for exe in ("postgres","psql","pgbench","pg_ctl","initdb","pg_isready"):
        sp.run([pg/"bin"/exe,"--version"],check=True,env=dict(PATH="/usr/bin:/bin",LC_ALL="C"))
    for runner in run.w.suites():
        runner.fixture.write(root/"lab")
    samples = root/"samples"
    if args.finish:
        shutil.copytree(WORK/"test/samples/check",samples/"check")
    else:
        run.exercise(root,"check",host,expected)
    checked = readback.read(samples/"check")
    require(checked.host==host and checked.bins==expected,"control copy")
    readback.display(checked)
    if full:
        for key in run.w.ROUNDS[1:]:
            run.exercise(root,key,host,expected)
        target = WORK/"tables"
        runs = readback.series(samples)
        vectors = host_report.outputs(runs,target)
        host_report.display(runs,vectors)
        write_local(target/"local.html",mode,vectors)
        print("Open",target/"local.html")
    print("Records in",samples)


if __name__=="__main__":
    main()
