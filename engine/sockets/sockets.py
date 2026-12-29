"""Freeze the eight layouts, keeping the query and all four key streams."""
from pathlib import Path
import json
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"scaling"))
import study
import verify as width
from study import digest, require

BUILDS = ("native","kpool","kfixed")
GROUPS = tuple((k,j or 4,"poll" if j else "blocking")
               for k in (6,4) for j in (1,2,4,0))
STEP = (0,1,7,2,6,3,5,4)
STAGES = {"zcheck":(411113,1,list(BUILDS))}
STAGES.update({f"z{i}":(411113+31*i,2,list(BUILDS)) for i in range(1,7)})


def epoch(stage):
    return 0 if stage=="zcheck" else int(stage[1])-1


def cases(stage):
    return study.CHECK if stage=="zcheck" else study.CASES


def order(e,rank):
    block,offset = divmod(12*e+rank,8)
    labels = list(range(8))
    random.Random(411739+block).shuffle(labels)
    return [labels[(offset+i)%8] for i in STEP]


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
                b'"$HOME/lab/conf/sockets" '+args.encode()).replace(b"STEP scale",b"STEP sockets")
    return result


def manifest(files):
    doc = dict(groups=GROUPS,stages=STAGES,step=STEP,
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
    body = (study.HERE/"scale.c").read_text(encoding="utf-8")
    a,b = body.index("static void worker("),body.index("static void print_session(")
    client = (HERE/"poll.c").read_text(encoding="utf-8")
    body = body[:a]+client+"\n"+body[b:]
    edits = (
        ("int hot, pid;", "int hot, pid, sent, done, polls;"),
        ("static int profile,", "static int clients, blocking;\nstatic int profile,"),
        ("i<n;++i) send_token(commands[(first+i)%n]",
         "i<clients;++i) send_token(commands[(first+i)%clients]"),
        ("w<n;++w) expect(replies[w]", "w<clients;++w) expect(replies[w]"),
        ("        counters_for(children[w],v);",
         "        memset(v,0,sizeof(v));\n        if (w<clients) counters_for(children[w],v);"),
        (r'\"workers\":[",code,n,calls);',r'\"clients\":%d,\"blocking\":%d,\"workers\":[",code,n,calls,clients,blocking);'),
        ("(int)children[w]", "(int)children[w%clients]"),
        ("            putchar(']');",r'''            printf(",%d,%d,%d]",s->sent,s->done,s->polls);'''),
        ("policy=profile==PIN ? code : WIDE;",'''if (code<0 || code>=8) fail("setting");
    policy=code<4 ? WIDE : FOUR;
    blocking=(code%4==3);
    clients=blocking ? 4 : 1<<(code%4);'''),
        ("argc<5","argc!=12"),
        ("profile<0 || profile>STARTUP","profile!=PIN"),
    )
    for before,after in edits:
        require(body.count(before)==1,before)
        body = body.replace(before,after)
    i = body.index("static void group(")
    tail = body[i:]
    loop = "for (int w=0;w<n;++w)"
    require(tail.count(loop)==4,"worker lifetimes")
    return (body[:i]+tail.replace(loop,"for (int w=0;w<clients;++w)")).encode()


if __name__=="__main__":
    require(__debug__,"run without -O")
    for s,files in frozen().items():
        _,reps,builds = STAGES[s]
        jobs = reps*len(builds)*len(files)
        print(s,jobs,jobs*128,jobs*128*960)
    if len(sys.argv)==3 and sys.argv[1]=="--client":
        with Path(sys.argv[2]).open("xb") as file:
            file.write(program())
    elif len(sys.argv)==2:
        write(Path(sys.argv[1]))
