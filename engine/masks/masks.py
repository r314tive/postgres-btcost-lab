"""A common mask for one to four local socket pairs."""
from pathlib import Path
import json
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"placement"))
from positions import study, width, digest, require
import make_client

BUILDS = ("native","kpool","kfixed")
CPUS = (2,4,6)
POLICIES = tuple(f"{k}cpu{n}" for k in CPUS for n in range(1,5))
STAGES = {"mcheck":(311311,1,list(BUILDS))}
STAGES.update({f"m{i}":(311311+23*i,2,list(BUILDS)) for i in range(1,7)})


def epoch(stage):
    return 0 if stage=="mcheck" else int(stage[1])-1


def cases(stage):
    return study.CHECK if stage=="mcheck" else study.CASES


def readers(code):
    return code%4+1


def order(e,rank):
    seq = list(range(len(POLICIES)))
    random.Random(315139+rank).shuffle(seq)
    return seq[2*e:]+seq[:2*e]


def allowed(cpus,policy,e,rank,w,backend):
    shift = (e+rank)%6
    rotated = cpus[shift:]+cpus[:shift]
    return sorted(rotated[:int(policy[0])])


def program():
    body = make_client.program().decode()
    start = body.index("    switch (policy) {")
    end = body.index("\n}\n",start)
    body = body[:start]+"""    (void)w;
    (void)backend;
    return k<2*(1+policy/4);"""+body[end:]
    for old,new in (("n=code<ONE ? 4 : 1;","n=code%4+1;"),
                    ("policy>FREE","policy>11"),("argc!=12","argc!=16")):
        require(body.count(old)==1,old)
        body = body.replace(old,new)
    return body.encode()


def programs():
    files = study.frozen()
    result = {}
    for stage in STAGES:
        source = files["p"+stage[1:]]
        e = epoch(stage)
        result[stage] = {}
        for rank,c in enumerate(cases(stage)):
            name = c+"-pinned-live.sql"
            body = source[name]
            previous = b'"$HOME/lab/conf/scale" '+study.command(1,e,rank).encode()
            args = " ".join(map(str,(1,e,rank,*order(e,rank))))
            require(body.count(previous)==body.count(b"STEP scale")==1,name)
            result[stage][name] = body.replace(previous,
                b'"$HOME/lab/conf/masks" '+args.encode()).replace(b"STEP scale",b"STEP masks")
    return result


def manifest(files):
    doc = dict(policies=POLICIES,stages=STAGES,
               sql={s:{n:digest(b) for n,b in f.items()} for s,f in files.items()})
    return (json.dumps(doc,sort_keys=True,indent=1)+"\n").encode()


def frozen():
    sql = programs()
    require(manifest(sql)==(HERE/"inputs.json").read_bytes(),"changed inputs")
    return sql


def write(lab):
    for stage,files in frozen().items():
        target = lab/stage
        if not target.exists():
            study.earlier.old.write(files,target)
        require(files=={p.name:p.read_bytes() for p in target.glob("*.sql")},stage)


if __name__=="__main__":
    require(__debug__,"run without -O")
    for s,files in frozen().items():
        _,reps,builds = STAGES[s]
        jobs = reps*len(builds)*len(files)
        print(s,jobs,jobs*192,jobs*192*960)
    if len(sys.argv)==3 and sys.argv[1]=="--client":
        with Path(sys.argv[2]).open("xb") as file:
            file.write(program())
    elif len(sys.argv)==2:
        write(Path(sys.argv[1]))
