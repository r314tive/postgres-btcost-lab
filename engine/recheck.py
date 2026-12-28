"""Replay each extracted SQL prefix with psql in a new Unix-socket-only cluster.

Use on an isolated Linux test machine as an unprivileged user. Only run
trusted, locally reviewed SQL and binaries. No configured server is used.
"""
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

from paired import measure
from trial import CONF, sha, require, VAR


def check(source, key, build):
    require(build in ("bridge","project","seen") and key in ("hot","cold"), build)
    base = VAR/build/"bin"
    with tempfile.TemporaryDirectory(prefix="prefix-") as tmp:
        folder = Path(tmp).resolve()
        require(len(os.fsencode(folder)) < 87 and "'" not in str(folder), "short temp path required")
        d = folder/"data"

        def run(tool, *args):
            p = sp.run([base/tool, *args], cwd=folder, env={"LC_ALL":"C","PATH":"/usr/bin:/bin",
                       "HOME":str(folder)}, capture_output=True, text=True, timeout=155)
            require(p.returncode==0, p.stderr[-500:])
            return p.stdout

        run("initdb","-D",d,"-U","lab","--encoding=UTF8","--locale=C",
            "--auth-local=trust","--auth-host=reject")
        with (d/"postgresql.conf").open("a") as out:
            out.write(CONF+f"\nlisten_addresses=''\nunix_socket_directories='{folder}'\nport=55634\n")
        try:
            run("pg_ctl","-D",d,"-l",folder/"server.log","-w","start")
            opts = ["-X","-qAt","-v","ON_ERROR_STOP=1","-h",folder,"-p","55634","-U","lab","-d","postgres"]
            trace = run("psql",*opts,"-f",source)
            require(run("psql",*opts,"-c","SELECT count(*) FROM pg_prepared_xacts").strip()=="0","pin")
            marker = re.search(r"^CASE "+key+r"\r?\n\s*",trace,re.M)
            require(marker, key)
            doc,_ = json.JSONDecoder().raw_decode(trace,marker.end())
            m = measure(doc)
            return dict(build=build, binary_sha=sha((base/"postgres").read_bytes()),
                        buffers=m.b, shape=m.shape, plan=doc[0])
        finally:
            if (d/"postmaster.pid").exists():
                run("pg_ctl","-D",d,"-m","fast","-w","stop")


def main():
    require(os.geteuid()!=0,"unprivileged user required")
    report = Path(sys.argv[1]).resolve()
    for test,w in sorted(json.loads(report.read_bytes())["witnesses"].items()):
        stage, build = test.split("/")
        source = (report.parent/w["file"]).resolve()
        require(source.parent==report.parent/"witnesses" and sha(source.read_bytes())==w["sha256"],test)
        for v,field in [("project","before"),(build,"after")]:
            r = check(source,w["key"],v)
            r.update(test=test,sql_sha=w["sha256"],expected=w[field])
            print(json.dumps(r,sort_keys=True,separators=(",",":")),flush=True)
            require(r["buffers"]==w[field],"prefix did not reproduce "+test)


if __name__=="__main__":
    main()
