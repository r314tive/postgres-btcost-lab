#!/usr/bin/env bash
# Run only on a fresh isolated Linux host as an unprivileged user.
# Inputs are trusted local Git checkouts of PostgreSQL and Experiment Workbench.
set -euo pipefail
export LC_ALL=C
[[ $# == 3 && $EUID -ne 0 ]] || { echo "usage: bash engine/replay.sh PG_GIT WB_GIT NEW_RUN_DIRECTORY" >&2; exit 2; }
src=$(cd "$(dirname "$0")" && pwd -P)
pg=$(cd "$1" && pwd -P)
wb=$(cd "$2" && pwd -P)
pgrev=9a96fa1fb5bb237355a81ae9580365c4193bb0fe
wbrev=165b9eded991c9604c072c9f0d8580ec822b023e
[[ $(git -C "$pg" rev-parse "$pgrev^{commit}") == "$pgrev" ]]
[[ $(git -C "$wb" rev-parse HEAD) == "$wbrev" && -z $(git -C "$wb" status --porcelain) ]]
[[ $(go env GOVERSION) == go1.26.12 && $(uname -s) == Linux && $(uname -m) == x86_64 ]]
mkdir -- "$3"
dest=$(cd "$3" && pwd -P)
mkdir "$dest/wb" "$dest/lab"
git -C "$pg" -c core.autocrlf=false archive "$pgrev" > "$dest/pg.tar"
git -C "$wb" -c core.autocrlf=false archive "$wbrev" | tar -xf - -C "$dest/wb"
(cd "$wb" && GOWORK=off GOPROXY=off CGO_ENABLED=0 go build -p 4 -trimpath -buildvcs=true -o "$dest/pgworkbench" ./cmd/pgworkbench)
export HOME=$dest
cd "$HOME"
mkdir tmp
export TMPDIR="$dest/tmp"
cp "$src"/{trial,batch,cycle,holdout,series,paired,targeted}.py lab/
mkdir lab/patches
cp "$src/../snapshot/"{project,tail,v2}.patch "$src/patches/"{bridge,seen}.patch lab/patches/
sed 's@tar xf /tmp/pg.tar@tar xf "$HOME/pg.tar"@' "$src/../snapshot/compile.sh" > compile.sh
bash compile.sh 8
bash "$src/build.sh" base v2 tail project bridge seen
python3 -B "$src/design.py" lab
python3 -B "$src/observe.py" lab
python3 -B "$src/horizon.py" lab
python3 -B "$src/cross.py" lab
python3 -B "$src/freeze.py" lab --manifest "$src/frozen/holdout.json"
# Pin the local builds as a separate replay. Leave the recorded binary hashes unchanged.
python3 -B - "$src/frozen/holdout.json" <<'PY'
import json, hashlib, sys
from pathlib import Path
x = json.loads(Path(sys.argv[1]).read_bytes())
x["binaries"] = {v: hashlib.sha256(Path("b8/variants",v,"bin/postgres").read_bytes()).hexdigest()
                 for v in x["binaries"]}
Path("lab/holdout.json").write_text(json.dumps(x,indent=2,sort_keys=True)+"\n")
PY
cd lab
python3 -u -B batch.py matrix
python3 -u -B cycle.py
python3 -u -B batch.py prior7 --folder prior7 --builds project seen --reps 1
python3 -u -B batch.py prior8 --folder prior8 --builds project seen --reps 1
python3 -u -B holdout.py
python3 -u -B series.py
python3 -u -B targeted.py
mkdir reports
cp holdout.json reports/
stages=(aa matrix bridge initial prior7 prior8 newfirst newsteady newprior7 newprior8 series horizon cross)
for stage in "${stages[@]}"; do
  cat "results/$stage/"[0-9][0-9][0-9][0-9].json > "$stage.jsonl"
done
python3 -B "$src/evidence.py" --dir reports --collect . --stages "${stages[@]}"
python3 -B "$src/decisions.py" --dir reports --write
python3 -B "$src/recheck.py" results.json > rechecked.jsonl
echo "Local evidence in $PWD/reports"
