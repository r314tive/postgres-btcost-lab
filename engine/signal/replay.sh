#!/usr/bin/env bash
# See engine/README.md for the toolchain. Use a disposable Linux host as a non-root user.
set -euo pipefail
export LC_ALL=C
[[ $# == 3 && $EUID -ne 0 ]] || { echo "usage: bash engine/signal/replay.sh PG_GIT WB_GIT NEW_RUN_DIRECTORY" >&2; exit 2; }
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
mkdir "$dest/wb" "$dest/lab" "$dest/tmp"
git -C "$pg" -c core.autocrlf=false archive "$pgrev" > "$dest/pg.tar"
git -C "$wb" -c core.autocrlf=false archive "$wbrev" | tar -xf - -C "$dest/wb"
(cd "$wb" && GOWORK=off GOPROXY=off CGO_ENABLED=0 go build -p 4 -trimpath -buildvcs=true -o "$dest/pgworkbench" ./cmd/pgworkbench)
export HOME=$dest TMPDIR="$dest/tmp"
cd "$HOME"
mkdir lab/patches
cp "$src/../trial.py" "$src/run_signal.py" lab/
cp "$src/../../snapshot/project.patch" "$src/../patches/seen.patch" "$src"/patches/*.patch lab/patches/
sed 's@tar xf /tmp/pg.tar@tar xf "$HOME/pg.tar"@' "$src/../../snapshot/compile.sh" > compile.sh
sed 's@tar xf /tmp/pg.tar@tar xf "$HOME/pg.tar"@' "$src/build.sh" > build.sh
bash compile.sh 8
bash build.sh project trace pulse seen guard proxy compact
python3 -B "$src/replay.py"
