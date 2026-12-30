"""Rebuild one of the two Ubuntu ZIPs from a checkout. No server or network."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent)]
import kit
import rounds
import keep

EARLIER = "5362d1dc6591d8059d597218df5e6a60b0c99b14e40c20d7ec08a029a5670a07"


def check_copies(folder,receipt):
    manifest = {s:keep.digest((folder/s/"files.json").read_bytes()) for s in keep.ROUNDS}
    keep.require(manifest==receipt["saved"]==receipt["reopened"],"saved copies")
    keep.require(len(set(manifest.values()))==7,"distinct schedules")
    keep.require(receipt["original_zip"]==receipt["restored_zip"],"recovered ZIP")
    return receipt["original_zip"]


def rebuild(folder,target,expected):
    rounds.check(folder,"",False)
    inputs = kit.files()

    def read(name):
        group,item = name.split("/",1)
        if group=="source":
            return inputs[item]
        keep.require(group=="samples","input group")
        return (folder/item).read_bytes()

    with TemporaryDirectory() as work:
        base = Path(work)
        info,names = keep.rebuild(read,base)
        path = base/"result.zip"
        keep.save(path,base,names)
        data = path.read_bytes()
    keep.require(keep.digest(data)==expected,"rebuilt ZIP differs")
    if target:
        with target.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        keep.require(target.read_bytes()==data,"output differs")
    print(info)
    print("Matched",len(names),"files and the original ZIP.",expected)


def main():
    cli = ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument("--earlier",action="store_true",help="use the run from the interruption test")
    cli.add_argument("--save",type=Path,help="new ZIP outside the records directory")
    args = cli.parse_args()
    keep.require(__debug__ and sys.version_info>=(3,10),"use Python 3.10+ without -O")
    sys.dont_write_bytecode = True
    os.umask(0o077)
    if args.earlier:
        folder = HERE.parent/"portable/generic"
        expected = EARLIER
    else:
        folder = HERE/"complete"
        receipt = json.loads((HERE/"receipt.json").read_bytes())
        keep.require(keep.digest((HERE/"rounds.py").read_bytes())==receipt["copier"],"copier")
        transfer = json.loads((HERE.parent/"portable/transfer.json").read_bytes())
        keep.require(receipt["application"]==transfer["ubuntu_app"],"application")
        clock = receipt["elapsed_s"]
        keys = {"elapsed","controls","six","save","rebuild","verify"}
        keep.require(set(clock)==keys and all(v>0 for v in clock.values()),"elapsed time")
        parts = clock["controls"]+clock["six"]+clock["save"]
        keep.require(parts<=clock["elapsed"]+2,"duration of all stages")
        expected = check_copies(folder,receipt)
    if args.save:
        keep.require(not args.save.exists() and not args.save.is_symlink(),"choose a new ZIP name")
        keep.require(folder.resolve() not in args.save.resolve().parents,"save outside the records")
    rebuild(folder,args.save,expected)


if __name__=="__main__":
    main()
