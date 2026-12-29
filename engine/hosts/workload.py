"""Reuse the placement schedules and the four rotations on one Linux host."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
sys.path[:0] = [str(ENGINE/n) for n in ("placement","rotation","roundtrip")]
import positions as p
import surround
import check_place
import rotation as y
import check_rotate
import pgbench
from positions import study, width, records, require, digest
from followup import Followup

# Keep the original SQL, including the shuffled group codes and the seeds.
POLICIES = (*p.POLICIES[:-1],"three")
BUILDS = p.BUILDS
STAGES = p.STAGES
epoch, cases, order, frozen = p.epoch, p.cases, p.order, p.frozen
write = p.write
ROUNDS = ("check","1","2","3","4","5","6")
SERVERS = (*BUILDS,"kknown")


def readers(code):
    return 3 if code==7 else p.readers(code)


def allowed(cpus,policy,e,rank,w,backend):
    return p.allowed(cpus,"free" if policy=="three" else policy,e,rank,w,backend)


def program():
    source = surround.program()
    old = b"n=code<ONE ? 4 : 1;"
    require(source.count(old)==1 and POLICIES[7]=="three","unexpected placement client")
    return source.replace(old,b"n=code==FREE ? 3 : (code<ONE ? 4 : 1);")


WIRE = (study.earlier.inputs.OLD/"wire.c").read_bytes()
SOURCE = digest(WIRE+program())


def client(data,stage,job):
    yield from check_place.client(data,stage,job,fixture=sys.modules[__name__],
                                  source=SOURCE,split=True)


def suites():
    return (Followup(sys.modules[__name__],"place",client,None,32,70778880),
            Followup(y,"rotate",check_rotate.client,None,64,141557760,check_rotate.price.ADDED))


def parts(round_id):
    require(round_id in ROUNDS,"round")
    for run,prefix in zip(suites(),"ty"):
        stage = prefix+round_id
        yield run,stage,{stage:run.fixture.frozen()[stage]}


if __name__=="__main__":
    require(__debug__,"run without -O")
    for key in ROUNDS:
        for runner,stage,sql in parts(key):
            _,reps,builds = runner.fixture.STAGES[stage]
            clusters = len(sql[stage])*reps*len(builds)
            print(stage,clusters,clusters*runner.per_cluster*3840)
    print("place",SOURCE)
    print("rotate",check_rotate.SOURCE)
