"""Reproduce the reason for stopping after x2. No estimates from this run."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json

import turns as f
import make_turns
import check_turns
import records
import audit_runs
from turns import require

HERE = Path(__file__).resolve().parent
OLD = f.digest((f.study.earlier.inputs.OLD/"wire.c").read_bytes()+make_turns.program(first=True))
EXPECTED = ("x2",26,"long","kpool",0,4,7,0,0,1,0,0)


def inspect(root):
    stages = {"xcheck":(311117,1,list(f.BUILDS))}
    stages.update({f"x{i}":(311117+19*i,2,list(f.BUILDS)) for i in range(1,7)})
    before = json.loads((HERE/"first.json").read_bytes())
    now = json.loads((HERE/"inputs.json").read_bytes())
    files = f.frozen()
    for key in ("arms","groups","sequences"):
        require(before[key]==now[key],"different order")
    require(before["stages"]==json.loads(json.dumps(stages)),"old seeds")
    sql = {}
    for key in ("xcheck","x1","x2"):
        sql[key] = files["v"+key[1:]]
        require(before["sql"][key]=={n:f.digest(b) for n,b in sql[key].items()},"old SQL")
    records.unpack(HERE/"first.tar.gz",root,sql,stages)
    require(audit_runs.inspect(root,root/"audit")==150,"cluster count")
    conflicts = []
    rejected = []
    for key,files in sql.items():
        plan = records.queue(root,files,key,stages)
        n = 0
        for i,job in enumerate(plan["queue"]):
            r = json.loads((root/"results"/key/f"{i:04d}.json").read_bytes())
            records.receipt(r,plan,i,files)
            data = r["catalog"]["steps"]["turns"]
            try:
                list(check_turns.client(data,"v"+key[1:],job,source=OLD))
            except ValueError as exc:
                require(str(exc)=="CPU changed without migration",str(exc))
                rejected.append((key,i))
            for g in data["groups"]:
                for j,b in enumerate(g["blocks"]):
                    for w,sample in enumerate(b[7:]):
                        for side in range(2):
                            start,end,moves = (sample[k+side] for k in (12,14,10))
                            n += 1
                            if start!=end and moves==0:
                                conflicts.append((key,i,r["case"],r["build"],r["rep"],
                                                  g["code"],j,w,side,start,end,moves))
        print(key,n,"pairs of CPU readings")
    require(rejected==[EXPECTED[:2]] and conflicts==[EXPECTED],"unexpected discrepancy")
    print("Reproduced the stop",*conflicts)


if __name__=="__main__":
    require(__debug__,"run without -O")
    with TemporaryDirectory() as work:
        inspect(Path(work))
