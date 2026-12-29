"""Frozen SQL, group order and expected work per reader."""
from pathlib import Path
import json
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "readers"))
import prepare as earlier
import records
from evidence import digest, require
sys.path.insert(0, str(HERE))

COUNTS = (1, 2, 3, 4, 6, 8, 12)
FRESH = (1, 2, 4, 8, 12)
SCHEDULING = ("wide", "four", "paired", "two", "long", "plain")
PROFILES = ("width", "pin", "startup")
MODES = ("even", "packed", "only8", "only7")
ORDER = (0, 1, 1, 0, 1, 0, 0, 1)
CASES = tuple(sorted(earlier.GRID))
CHECK = earlier.CHECK
EPOCHS = 6
BUILDS = tuple(earlier.BUILDS)
STAGES = {}
INFO = {}

for profile, prefix in enumerate(("w", "p", "s")):
    for e in range(-1, EPOCHS):
        stage = prefix + ("check" if e < 0 else str(e + 1))
        builds = BUILDS if profile == 0 else BUILDS[:-1]
        STAGES[stage] = (290000 + 100*profile + 7*(e+1), 1 if e < 0 else 2, list(builds))
        INFO[stage] = (profile, e)
CONTROLS = tuple(k for k,(_,e) in INFO.items() if e < 0)
TIMED = tuple(k for k in STAGES if k not in CONTROLS)


def order(profile, epoch, rank):
    entries = list((COUNTS, range(len(SCHEDULING)), FRESH)[profile])
    random.Random(291567 + 30*profile + rank).shuffle(entries)
    offset = epoch % len(entries)
    return entries[offset:] + entries[:offset]


def groups(profile, epoch, rank):
    for code in order(profile, epoch, rank):
        n = 4 if profile == 1 else code
        length = 3840 if profile == 1 and code == 4 else 960
        name = SCHEDULING[code] if profile == 1 else "wide"
        yield code, n, length//n, name


def design(profile, epoch, rank, n):
    modes = 4 if profile == 0 else 2
    for j in range(4 if profile == 2 else 8):
        pair = j if profile == 2 else j//2
        arm = 1 if profile == 2 else ORDER[j] ^ ((rank + epoch) % 2)
        hot = (rank + 2*epoch + pair) % n
        first = (2*rank + 5*epoch + 3*pair) % n
        for k in range(modes):
            yield (j+k+rank+epoch) % modes, arm, pair, hot, first


def counts(n, calls, mode, hot):
    if mode == 1:
        return [min(calls, max(0, n*calls//4 - ((i-hot) % n)*calls)) for i in range(n)]
    return [{0:calls//4, 2:0, 3:calls}[mode]]*n


def command(profile, epoch, rank):
    return " ".join(map(str, (profile,epoch,rank,*order(profile,epoch,rank))))


def programs():
    # Keep the original table, outstanding write and both queries verbatim.
    prior = earlier.frozen()
    result = {}
    client = b'"$HOME/lab/conf/readers"'
    for stage,(profile,e) in INFO.items():
        check = e < 0
        source = prior["ctest" if check else "cfirst"]
        files = {}
        for rank, case in enumerate(CHECK if check else CASES):
            name = case + "-pinned-live.sql"
            body = source[name]
            args = command(profile,max(e,0),rank).encode()
            require(body.count(client)==body.count(b"STEP readers")==1, name)
            sql = body.replace(client, b'"$HOME/lab/conf/scale" ' + args).replace(
                b"STEP readers", b"STEP scale")
            require(body.split(client)[0] == sql.split(b'"$HOME/lab/conf/scale"')[0], name)
            files[name] = sql
        result[stage] = files
    return result


def source():
    return digest((earlier.inputs.OLD/"wire.c").read_bytes() + (HERE/"scale.c").read_bytes())


def manifest(sql):
    data = dict(cases=CASES, checks=CHECK, profiles=PROFILES, modes=MODES,
                readers=COUNTS, fresh=FRESH, scheduling=SCHEDULING, order=ORDER,
                stages=STAGES, info=INFO, sql={s:{n:digest(b) for n,b in f.items()}
                                                for s,f in sql.items()})
    return (json.dumps(data, sort_keys=True, indent=1)+"\n").encode()


def frozen():
    sql = programs()
    require(manifest(sql)==(HERE/"inputs.json").read_bytes(), "changed inputs")
    return sql


def planned():
    for stage,files in frozen().items():
        profile,e = INFO[stage]
        _,reps,builds = STAGES[stage]
        jobs = len(files)*reps*len(builds)
        blocks = calls = 0
        for _,n,length,_ in groups(profile,max(0,e),0):
            count = jobs * len(list(design(profile,max(0,e),0,n)))
            blocks += count
            calls += count*n*length
        yield stage, jobs, blocks, calls


def write(folder):
    for stage,files in frozen().items():
        directory = folder/stage
        if not directory.exists():
            earlier.old.write(files,directory)
        require(files=={p.name:p.read_bytes() for p in directory.glob("*.sql")}, stage)


if __name__ == "__main__":
    require(__debug__, "run without -O")
    if len(sys.argv)>1:
        write(Path(sys.argv[1]))
    for record in planned():
        print(*record)
