"""The original price template with four rotations of its statement labels."""
from pathlib import Path
import json
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"price"))
import fixture as q
from fixture import digest, require, study

BUILDS = ("native","kpool","kfixed","kknown")
STAGES = {"ycheck":(369101,1,list(BUILDS))}
STAGES.update({f"y{i}":(369101+i*23,2,list(BUILDS)) for i in range(1,7)})


def epoch(stage):
    return 0 if stage=="ycheck" else int(stage[1])-1


def cases(stage):
    return study.CHECK if stage=="ycheck" else study.CASES


def order(e,rank):
    # Shuffle labels within sets of four histories. Each occupies every
    # position once in the set. Each ordered pair occurs once as neighbours.
    seq = list(range(4))
    random.Random(376001+11*e+rank//4).shuffle(seq)
    return [seq[(i+rank)%4] for i in q.STEP]


def programs():
    result = {}
    files = q.frozen()
    for stage in STAGES:
        source = files["q"+stage[1:]]
        e = epoch(stage)
        result[stage] = {}
        for rank,c in enumerate(cases(stage)):
            name = c+"-pinned-live.sql"
            body = source[name]
            previous = b'"$HOME/lab/conf/price" '
            previous += " ".join(map(str,(e,rank,*q.order(e,rank)))).encode()
            args = " ".join(map(str,(e,rank,*order(e,rank))))
            require(body.count(previous)==body.count(b"STEP price")==1,name)
            result[stage][name] = body.replace(previous,
                b'"$HOME/lab/conf/rotate" '+args.encode()).replace(b"STEP price",b"STEP rotate")
    return result


def manifest(files):
    doc = dict(readers=4,step=q.STEP,arms=q.ARMS,modes=study.MODES,stages=STAGES,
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


def program():
    body = (q.HERE/"price.c").read_text(encoding="utf-8")
    for old,new in (
        ("static int epoch, rank, n, calls;","static int epoch, rank, n, calls, rotation;"),
        ('printf("{\\"n\\":%d,\\"calls\\":%d,\\"workers\\":[",n,calls);',
         'printf("{\\"rotation\\":%d,\\"n\\":%d,\\"calls\\":%d,\\"workers\\":[",rotation,n,calls);'),
        ('(step[t]+p+rank+epoch)%ARMS','(step[t]+p+rank+epoch+rotation)%ARMS'),
        ('if (n!=1 && n!=4 && n!=8) fail("width");',
         'if (n!=4 || rotation<0 || rotation>=4) fail("rotation");'),
        ('argc!=6','argc!=7'),
        ('n=atoi(argv[i]);','n=4;\n        rotation=atoi(argv[i]);'),
    ):
        require(body.count(old)==1,old)
        body = body.replace(old,new)
    return body.encode()


if __name__=="__main__":
    require(__debug__,"run without -O")
    if len(sys.argv)==3 and sys.argv[1]=="--client":
        with Path(sys.argv[2]).open("xb") as file:
            file.write(program())
    else:
        for s,files in frozen().items():
            _,reps,builds = STAGES[s]
            jobs = reps*len(builds)*len(files)
            print(s,jobs,jobs*256,jobs*256*960)
        if len(sys.argv)>1:
            write(Path(sys.argv[1]))
