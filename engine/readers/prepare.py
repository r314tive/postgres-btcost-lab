"""Generate and freeze the four-reader SQL. This does not start a database."""
from pathlib import Path
import csv
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
RULES = HERE.parent / "rules"
sys.path.insert(0,str(RULES))
import inputs
import old
from evidence import require, digest

BUILDS = inputs.BUILDS
TIMED = ("cfirst","csecond","cthird")
STAGES = {
    "ctest":  (291201, 1, BUILDS),
    "cfirst": (291203, 2, BUILDS),
    "csecond":(291207, 2, BUILDS),
    "cthird": (291211, 2, BUILDS),
}
# Number of updates, extra rows with ver = 7, statistics, tenants, key, rows.
GRID = {
    "small":  (473,   5, "fresh", 1, 7, 12000),
    "many":   (473, 108, "fresh", 1, 7, 12000),
    "below":  (599,   6, "stale", 1, 7, 12000),
    "middle": (715,  50, "fresh", 1, 7, 12000),
    "broad":  (715, 102, "fresh", 1, 7, 12000),
    "long":   (1033,  5, "stale", 1, 7, 12000),
    "both":   (1033,112, "fresh", 1, 7, 12000),
    "cheap":  (274,   5, "fresh", 1, 7, 12000),
    "other":  (1129,  5, "fresh", 1, 6, 12000),
    "common": (1129,438, "fresh", 1, 7, 12000),
    "hidden": (1129,438, "stale", 1, 7, 12000),
    "drift":  (1132,557, "drift",43, 7, 12000),
}
CHECK = ("s24","s43")
MODES = ("only8","even","one","only7")
ORDER = (0,1,1,0,1,0,0,1)
N = 240


def client_hash():
    return digest((inputs.OLD/"wire.c").read_bytes() + (HERE/"readers.c").read_bytes())


def programs():
    def client(row):
        before = inputs.outcomes.make(row).decode()
        body = inputs.cases.timing.BLOCK + (inputs.OLD/"lifecycle.sql").read_text()
        wire = (inputs.OLD/"wire.sql").read_text().replace('lab/conf/wire"', 'lab/conf/readers"')
        return inputs.cases.w.once(before,body,wire.replace("STEP wire","STEP readers")).encode()
    controls = {c+"-pinned-live.sql":client(inputs.grid()[c]) for c in CHECK}
    timed = {c+"-pinned-live.sql":client(row) for c,row in GRID.items()}
    def prefix(body):
        marker = b"\\echo CASE cold\n\\g"
        require(body.count(marker)==1, "prefix")
        return hashlib.sha256(body.split(marker)[0]+marker).hexdigest()
    with (inputs.OLD/"tables/input-overlap.csv").open(newline="") as f:
        previous = {r["prefix_sha256"] for r in csv.DictReader(f)}
    original = inputs.queries()["rfirst"]
    previous.update(map(prefix,original.values()))
    require(all(prefix(body)==prefix(original[name]) for name,body in controls.items()),"controls")
    now = set(map(prefix,timed.values()))
    require(len(now)==12 and not previous.intersection(now), "repeated prefix")
    return {stage: controls if stage=="ctest" else timed for stage in STAGES}


def manifest(sql):
    doc = dict(grid=GRID, checks=CHECK, calls=N, modes=MODES, order=ORDER,
               stages=STAGES, client=client_hash(), files={
               stage:{k:digest(data) for k,data in files.items()} for stage,files in sql.items()})
    return (json.dumps(doc,indent=2,sort_keys=True)+"\n").encode()


def frozen():
    sql = programs()
    require(manifest(sql)==(HERE/"inputs.json").read_bytes(),"changed reader workload")
    return sql


def write(folder):
    for stage,files in frozen().items():
        target = Path(folder)/stage
        if not target.exists():
            old.write(files,target)
        require(files=={p.name:p.read_bytes() for p in target.glob("*.sql")},target)
        print(stage,len(files),len(files)*len(BUILDS)*STAGES[stage][1])


if __name__=="__main__":
    require(__debug__,"run without -O")
    write(sys.argv[1])
