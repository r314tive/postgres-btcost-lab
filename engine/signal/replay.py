"""Replay all stages on a fresh isolated Linux host prepared by replay.sh."""
from pathlib import Path
import json
import audit
from trial import LAB,VAR,sha,require
import run_signal
import report
from fixtures import design


def main():
    directory=LAB/"regeneration"
    directory.mkdir(exist_ok=True)
    records={}
    builds={}
    cli=set()
    for stage,(make,seed,n,variants) in audit.STAGES.items():
        folder=LAB/stage
        if not folder.exists():
            design.save(make(),folder)
        run_signal.execute(stage,variants,seed,n)
        result=LAB/"results"/stage
        raw=(result/"schedule.json").read_bytes()
        require((result/"complete").read_text().strip()==sha(raw),stage)
        meta=audit.read(raw)
        rows=[audit.read(p.read_bytes()) for p in sorted(result.glob("[0-9][0-9][0-9][0-9].json"))]
        audit.check_stage(stage,meta,rows,builds,replication=True)
        cli.update(r["cli_sha"] for r in rows)
        records[stage]=rows
    require(len(cli)==1,"CLI changed")
    summary=report.report(records)
    (directory/"results.json").write_bytes((json.dumps(summary,indent=1,sort_keys=True)+"\n").encode())
    (directory/"results.md").write_bytes(report.render(summary).encode())
    print(report.render(summary))


if __name__=="__main__":
    main()
