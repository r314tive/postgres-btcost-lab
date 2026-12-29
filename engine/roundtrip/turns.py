"""Schedules for Result and the actual lookup at two libpq windows."""
from pathlib import Path
import json
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"placement"))
from positions import study, width, require, digest, allowed

BUILDS = ("native","kpool","kfixed")
GROUPS = tuple(("wide",n) for n in study.COUNTS)+(("together",4),("across",4))
ARMS = (("result",1),("lookup",1),("result",8),("lookup",8))
SEQUENCES = ((0,1,3,2),(1,2,0,3),(2,3,1,0),(3,0,2,1))
STAGES = {"vcheck":(317111,1,list(BUILDS))}
STAGES.update({f"v{i}":(317111+19*i,2,list(BUILDS)) for i in range(1,7)})


def epoch(stage):
    return 0 if stage=="vcheck" else int(stage[1])-1


def cases(stage):
    return study.CHECK if stage=="vcheck" else study.CASES


def order(e,rank):
    seq = list(range(len(GROUPS)))
    random.Random(315017+rank).shuffle(seq)
    return seq[e:]+seq[:e]


def design(e,rank,n):
    for i in range(4):
        hot = (rank+2*e+i)%n
        first = (2*rank+5*e+3*i)%n
        for arm in SEQUENCES[(rank+e+i)%4]:
            for j in range(2):
                yield (j+i+rank+e)%2,arm,i,hot,first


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
                b'"$HOME/lab/conf/turns" '+args.encode()).replace(b"STEP scale",b"STEP turns")
    return result


def manifest(files):
    doc = dict(groups=GROUPS,arms=ARMS,sequences=SEQUENCES,stages=STAGES,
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
        print(s,jobs,jobs*288,jobs*288*960)
    if len(sys.argv)>1:
        write(Path(sys.argv[1]))
