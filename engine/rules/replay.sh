#!/usr/bin/env bash
# Run only on a fresh isolated Linux host with a disposable HOME.
set -euo pipefail
export LC_ALL=C
if [[ $EUID == 0 || ( $# != 3 && $# != 4 ) || ( $# == 4 && $4 != --build-only ) ]]; then
    echo "usage: bash replay.sh PG_GIT WB_GIT NEW_RUN_DIRECTORY [--build-only]" >&2
    exit 2
fi
src=$(cd "$(dirname "$0")" && pwd -P)
pg=$(cd "$1" && pwd -P)
wb=$(cd "$2" && pwd -P)
pgrev=9a96fa1fb5bb237355a81ae9580365c4193bb0fe
wbrev=165b9eded991c9604c072c9f0d8580ec822b023e
[[ $(git -C "$pg" rev-parse "$pgrev^{commit}") == "$pgrev" ]]
[[ $(git -C "$wb" rev-parse HEAD) == "$wbrev" && -z $(git -C "$wb" status --porcelain) ]]
mkdir -m 700 -- "$3"
dest=$(cd "$3" && pwd -P)
socket="$dest/tmp/bt-workbench-xxxxxxxx/.tmp/native/single/data/.s.PGSQL.15633"
[[ "$dest" =~ ^/[a-zA-Z0-9_./-]+$ && ${#socket} -lt 108 ]]
mkdir "$dest/wb" "$dest/lab" "$dest/tmp"
git -C "$pg" -c core.autocrlf=false archive "$pgrev" > "$dest/pg.tar"
git -C "$wb" -c core.autocrlf=false archive "$wbrev" | tar -xf - -C "$dest/wb"
(cd "$wb" && GOWORK=off GOPROXY=off CGO_ENABLED=0 go build -p 4 -trimpath -buildvcs=true -o "$dest/pgworkbench" ./cmd/pgworkbench)
export HOME="$dest" TMPDIR="$dest/tmp"
cd "$HOME"
mkdir lab/patches lab/conf
cp "$src/../trial.py" "$src/../signal/run_signal.py" "$src/../budget/driver.py" lab/
cp "$src/../../snapshot/project.patch" lab/patches/
old="$src/../confidence"
cp "$old"/{wire.c,perf.c,horizon.c,makeperf.sh} lab/conf/
cp "$old"/patches/{kplus,kpool}.patch "$src"/patches/{kfixed,klinear}.patch lab/patches/
cp "$src"/{run.sh,build.sh} lab/
python3 -B "$src/patches.py" "$HOME/pg.tar"
python3 -B "$src/inputs.py" "$HOME/lab"
sed 's@tar xf /tmp/pg.tar@tar xf "$HOME/pg.tar"@' "$src/../../snapshot/compile.sh" > compile.sh
bash compile.sh 8
bash lab/build.sh
if [[ ${4:-} == --build-only ]]; then exit 0; fi
bash lab/run.sh
python3 -B "$src/verify.py" "$HOME/analysis" --lab "$HOME/lab"
