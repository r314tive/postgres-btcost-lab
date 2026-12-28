"""Pay for the first lookup and measure all 16 visits in one prepared statement."""
import json
from pathlib import Path
import re
from trial import LAB, VAR, run, sha, require

CASES = ("t002808", "t002827", "t002844")
ARM = "released-analyze"
BUILDS = ("project", "bridge")
N = 16


def program(body):
    sql = body.decode("utf8").replace("\\g /dev/null\n","")
    first = "\\echo CASE hot\n\\g\n"
    require(sql.count(first)==1, "hot marker")
    # psql \g re-executes the last command, \qecho writes to the selected output.
    block = [first, "\\getenv labroot HOME\n\\set trace :labroot '/lab/visits.out'\n\\o :trace\n"]
    block.extend(f"\\qecho VISIT {j}\n\\g\n" for j in range(2,N+1))
    block.append("\\o\n")
    return sql.replace(first, "".join(block), 1).encode()


def parse(log):
    plans = []
    for match in re.finditer(r"^VISIT (\d+)\r?\n\s*", log, re.M):
        require(int(match[1]) == len(plans)+2, "visits out of order")
        doc, _ = json.JSONDecoder().raw_decode(log, match.end())
        require(len(doc)==1 and doc[0]["Plan"]["Actual Rows"]==1 and
                doc[0]["Plan"]["Actual Loops"]==1, "unexpected row count")
        plans.append(doc[0])
    require(len(plans)==N-1, "missing visits")
    return plans


def main():
    import fcntl
    from batch import jobs
    lock = (LAB / "batch.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    queue = jobs(CASES,[ARM],BUILDS,2,2826)
    files = {f"{c}-{ARM}.sql":program((LAB / "cases" / f"{c}-{ARM}.sql").read_bytes()) for c in CASES}
    bins = {v:sha((VAR / v / "bin/postgres").read_bytes()) for v in BUILDS}
    recipe = dict(stage="series", queue=queue, binaries=bins, sql={k:sha(x) for k,x in files.items()},
                  code={k:sha((LAB/k).read_bytes()) for k in ("trial.py","batch.py","series.py")})
    data = json.dumps(recipe, indent=1, sort_keys=True).encode()+b"\n"
    d = LAB/"results/series"
    d.mkdir(exist_ok=True,parents=True)
    spec = d/"schedule.json"
    if not spec.exists():
        spec.write_bytes(data)
    require(spec.read_bytes()==data, "series inputs changed")
    log = LAB/"visits.out"
    for i, (case, arm, build, rep) in enumerate(queue):
        path = d/f"{i:04d}.json"
        if path.exists():
            continue
        require(not (LAB/"pause").exists(), "paused")
        log.unlink(missing_ok=True)
        row = run(case, arm, build, rep, files[f"{case}-{ARM}.sql"])
        row.update(stage="series", index=i, visits=parse(log.read_text()))
        require(row["binary_sha"]==bins[build], build)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(json.dumps(row,separators=(",",":"),sort_keys=True).encode()+b"\n")
        tmp.replace(path)
        print(i+1,case,build,rep,len(row["visits"])+1,flush=True)
    (d/"complete").write_text(sha(data)+"\n")


if __name__=="__main__":
    main()
