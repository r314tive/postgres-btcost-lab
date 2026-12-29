"""Vary only which end of each socket runs on which guest CPU."""
from pathlib import Path
import json
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"scaling"))
import study
import verify as width
import records
from evidence import digest, require

BUILDS = study.BUILDS[:-1]
POLICIES = ("wide","four","together","across","half","one","apart","free")
STAGES = {"tcheck":(299501,1,list(BUILDS))}
STAGES.update({f"t{i}":(299501+13*i,2,list(BUILDS)) for i in range(1,7)})


def epoch(stage):
    return 0 if stage=="tcheck" else int(stage[1])-1


def cases(stage):
    return study.CHECK if stage=="tcheck" else study.CASES


def readers(code):
    return 4 if code < 5 else 1


def order(e,rank):
    seq = list(range(len(POLICIES)))
    random.Random(299930+rank).shuffle(seq)
    return seq[e:]+seq[:e]


def allowed(cpus,policy,e,rank,w,backend):
    shift = (e+rank)%6
    rotated = cpus[shift:]+cpus[:shift]
    if policy in ("free","wide"):
        return cpus
    if policy=="four":
        return sorted(rotated[:4])
    if backend:
        if policy=="across":
            w = (w+1)%4
        if policy=="half" and w>=2:
            w = 5-w
        if policy=="apart":
            w = 1
    return [rotated[w]]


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
                b'"$HOME/lab/conf/place" '+args.encode()).replace(b"STEP scale",b"STEP place")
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
        print(s,jobs,jobs*128,jobs*128*960)
    if len(sys.argv)>1:
        write(Path(sys.argv[1]))
