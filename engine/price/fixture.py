"""Two fixed keys, four arms, the same reader workloads."""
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

BUILDS = ("kfixed","kknown")
READERS = (1,4,8)
STEP = (0,1,3,2)
ARMS = "ABCD"
STAGES = {"qcheck":(299101,1,list(BUILDS))}
STAGES.update({f"q{i}":(299101+11*i,2,list(BUILDS)) for i in range(1,7)})


def epoch(stage):
    return 0 if stage=="qcheck" else int(stage[1])-1


def cases(stage):
    return study.CHECK if stage=="qcheck" else study.CASES


def order(e,rank):
    widths = list(READERS)
    random.Random(299200+rank).shuffle(widths)
    return widths[e%3:]+widths[:e%3]


def design(e,rank,n):
    for pair in range(4):
        hot = (rank+2*e+pair)%n
        first = (2*rank+5*e+3*pair)%n
        for j,t in enumerate(STEP):
            arm = (t+pair+rank+e)%4
            for k in range(4):
                mode = (j+k+pair+rank+e)%4
                yield mode,arm,pair,hot,first


def programs():
    files = study.frozen()
    result = {}
    for stage in STAGES:
        source = files["w"+stage[1:]]
        e = epoch(stage)
        result[stage] = {}
        for rank,c in enumerate(cases(stage)):
            name = c+"-pinned-live.sql"
            body = source[name]
            previous = b'"$HOME/lab/conf/scale" '+study.command(0,e,rank).encode()
            args = " ".join(map(str,(e,rank,*order(e,rank))))
            require(body.count(previous)==body.count(b"STEP scale")==1,name)
            result[stage][name] = body.replace(previous,
                b'"$HOME/lab/conf/price" '+args.encode()).replace(b"STEP scale",b"STEP price")
    return result


def manifest(files):
    doc = dict(readers=READERS,step=STEP,arms=ARMS,modes=study.MODES,stages=STAGES,
               sql={s:{n:digest(b) for n,b in f.items()} for s,f in files.items()})
    return (json.dumps(doc,sort_keys=True,indent=1)+"\n").encode()


def frozen():
    sql = programs()
    require(manifest(sql)==(HERE/"inputs.json").read_bytes(),"changed inputs")
    return sql


def source():
    return digest((study.earlier.inputs.OLD/"wire.c").read_bytes() +
                  (HERE/"price.c").read_bytes())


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
    if len(sys.argv)>1:
        write(Path(sys.argv[1]))
