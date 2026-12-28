"""Recreate the comparison from the saved records, or from a local Workbench run."""
from argparse import ArgumentParser
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib

import records
import measure
import mixcheck
import summary
from evidence import require

ROOT = records.ROOT


def workload(folder, sql, dest):
    """Check that the files used by the local driver match the original workload."""
    for stage, files in sql.items():
        local = folder / stage
        require({f.name:f.read_bytes() for f in local.glob("*.sql")} == files, stage)
        actual = set(p.name for p in (folder / "results" / stage).iterdir())
        expected = {name.split("/")[2] for name in records.names(sql)
                    if name.startswith(f"results/{stage}/")}
        require(actual == expected, "missing or extra record for " + stage)
    records.pack(folder, dest, sql)


def analyze(archive, sql, dest):
    out = dest / "tables"
    out.mkdir()
    with TemporaryDirectory() as td:
        folder = Path(td)
        records.unpack(archive, folder, sql)
        perf, short, plans = measure.collect(records.check(folder, out, sql), out)
    warm = measure.reduce_grid(perf, out)
    life = measure.reduce_grid(short, out, short=True)
    costs = measure.costs(warm[2], out)
    cases = measure.by_case(perf[measure.PRIMARY], plans, out)
    limits, risks = mixcheck.sensitivity(warm[0], out)
    with (out / "timed-calls.csv").open(newline="") as f:
        times = list(csv.DictReader(f))
    for label, blocks, calls in (("perf", 115200, 13824000), ("horizon", 19200, 1113600)):
        rows = [r for r in times if r["timer"] == label and r["stage"] != "rcheck"]
        require(sum(int(r["blocks"]) for r in rows) == blocks, label)
        require(sum(int(r["timed_calls"]) for r in rows) == calls, label)
    report = summary.report(warm, life, plans, costs, cases, limits, risks)
    (dest / "results.md").write_bytes(report.encode())
    print("Verified 1,148 clusters, 13,824,000 warmed calls and 19,200 fresh connections")
    print("\n".join(report.splitlines()[5:8]))


def compare(dest, saved=ROOT):
    source = saved / "tables"
    new = dest / "tables"
    require({p.name for p in source.iterdir()} == {p.name for p in new.iterdir()}, "table list")
    for p in source.iterdir():
        require(p.read_bytes() == (new / p.name).read_bytes(), p.name)
    require((saved / "results.md").read_bytes() == (dest / "results.md").read_bytes(),
            "report changed")
    print("Matched all saved tables and the report")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?", help="use a new directory")
    parser.add_argument("--lab", type=Path, help="directory with prepared SQL and results/")
    parser.add_argument("--archive", type=Path, help="alternative archive for recalculation")
    args = parser.parse_args()
    if args.lab and (args.archive or not args.destination):
        parser.error("--lab needs a destination and no --archive")
    if args.archive and not args.destination:
        parser.error("--archive needs a destination")
    require(__debug__, "run without -O to check assertions in the generators")
    sql = records.manifest()
    dest = args.destination
    source = args.archive or records.ARCHIVE
    if dest is not None:
        dest.mkdir(parents=True)
        if args.lab:
            source = dest / "runs.tar.gz"
            workload(args.lab, sql, source)
        analyze(source, sql, dest)
    else:
        with TemporaryDirectory() as td:
            analyze(source, sql, Path(td))
            compare(Path(td))
    print("Archive SHA-256", hashlib.sha256(source.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
