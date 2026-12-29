"""Check the cheap Linux requirements before downloading or building."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import socket
import subprocess as sp
import sys

import machine
from workload import require
from run import write_json


def main():
    cli = ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument("work",type=Path)
    cli.add_argument("--round",choices=["check","all"],default="check")
    cli.add_argument("--cpus")
    cli.add_argument("--kind",choices=machine.KINDS,default="unknown")
    args = cli.parse_args()
    require(__debug__ and sys.version_info>=(3,10),"use Python 3.10 or later without -O")
    data = machine.prepare(args.kind,args.cpus)
    print(json.dumps(data,sort_keys=True,indent=1))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",15633))
    with TemporaryDirectory(dir=args.work) as tmp:
        exe = Path(tmp)/"test"
        sp.run(["cc","-x","c","-","-lz","-lreadline","-o",exe],
               input="#include <zlib.h>\n#include <readline/readline.h>\nint main(void){return 0;}\n",
               text=True,check=True)
        sp.run([exe],check=True)
    for name in ("go","git","cc"):
        sp.run([name,"version" if name=="go" else "--version"],check=True)
    write_json(args.work/"preflight.json",data)


if __name__=="__main__":
    main()
