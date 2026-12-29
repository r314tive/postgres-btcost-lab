"""Bundle the source and frozen inputs needed to repeat the Linux test."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import gzip
import io
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUNDLE = "btcost-linux"

# No server binaries, downloaded source trees, credentials or build directories.
INCLUDE = """
. COPYRIGHT.postgresql matrix.py mix.py
snapshot SHA256SUMS compile.sh project.patch versions_sweep.py
snapshot/records t002643.json.gz t002808.json.gz t002827.json.gz t002844.json.gz t002854.json.gz
engine cross.py design.py horizon.py seen_design.py trial.py
engine/budget different.py driver.py workloads.py
engine/confidence allocperf.py audit_runs.py bounded.py cases.py challenge.py evidence.py
engine/confidence horizon.py lifecycle.sql measured.py meters.py old.py outcomes.py phases.py
engine/confidence pool.py replay_math.py runs.tar.gz safety.py spread.py wire.c wire.sql wire_stats.py
engine/confidence btpool.inc linear.h model.h simple.h perf.c horizon.c makeperf.sh
engine/confidence/patches kplus.patch kpool.patch native.patch kcache.patch kline.patch ksmall.patch
engine/confidence/tables input-overlap.csv training-cost.json
engine/dispatch timing.py
engine/frozen holdout.json
engine/hosts machine.py measures.py preflight.py readback.py host_report.py run.py workload.py linux.sh
engine/hosts kit.py test_hosts.py compare_page.py compare.template.html reference.json
engine/placement at_release.py check_place.py inputs.json location.c make_client.py positions.py surround.py
engine/price check_price.py fixture.py inputs.json known.c make_known.py price.c price_stats.py
engine/price run.sh launch_price.py
engine/readers inputs.json prepare.py readers.c
engine/rotation check_rotate.py inputs.json rotate_stats.py rotation.py
engine/roundtrip pgbench.py
engine/rules inputs.py patches.py records.py inputs.json replay.sh build.sh run.sh
engine/rules/patches kfixed.patch klinear.patch
engine/scaling contrasts.py early.py estimate.py followup.py inputs.json rebuild.py scale.c
engine/scaling score.py study.py triples.py verify.py
engine/scaling/tables paths.csv
engine/signal aliasing.py compact.py fixtures.py generate.py guard.py proxy.py regress.py reinsert.py run_signal.py
"""


def files():
    data = {"README.md":(HERE/"linux.md").read_bytes()}
    for line in INCLUDE.strip().splitlines():
        folder,*names = line.split()
        for name in names:
            item = Path(folder)/name
            if item.as_posix() in data or (ROOT/item).is_symlink():
                raise ValueError(item)
            data[item.as_posix()] = (ROOT/item).read_bytes()
    data["engine/hosts/linux.md"] = data["README.md"]
    data["SHA256SUMS"] = "".join(f"{sha256(data[k]).hexdigest()}  {k}\n" for k in sorted(data)).encode()
    return data


def write(target):
    with target.open("xb") as f, gzip.GzipFile(filename="",fileobj=f,mode="wb",mtime=0) as z:
        with tarfile.open(fileobj=z,mode="w",format=tarfile.USTAR_FORMAT) as t:
            for name,data in sorted(files().items()):
                info = tarfile.TarInfo(BUNDLE+"/"+name)
                info.size = len(data)
                info.mode = 0o644
                t.addfile(info,io.BytesIO(data))


def check(target):
    expected = {BUNDLE+"/"+n:b for n,b in files().items()}
    count = len(expected)
    with tarfile.open(target,"r:gz") as t:
        for item in t:
            data = expected.pop(item.name)
            if (not item.isfile() or item.mode!=0o644 or item.size!=len(data)
                    or t.extractfile(item).read()!=data):
                raise ValueError(item.name)
    if expected:
        raise ValueError(sorted(expected))
    print("Matched",count,"files")
    print(sha256(target.read_bytes()).hexdigest(),"",target.name)


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    if args.out:
        write(args.out)
    check(args.out or HERE/(BUNDLE+".tar.gz"))
