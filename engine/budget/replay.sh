#!/usr/bin/env bash
# See engine/README.md for the toolchain. Use a disposable Linux host as a non-root user.
set -euo pipefail
export LC_ALL=C
[[ $# == 3 && $EUID -ne 0 ]] || { echo "usage: bash engine/budget/replay.sh PG_GIT WB_GIT NEW_RUN_DIRECTORY" >&2; exit 2; }
src=$(cd "$(dirname "$0")" && pwd -P)
pg=$(cd "$1" && pwd -P)
wb=$(cd "$2" && pwd -P)
pgrev=9a96fa1fb5bb237355a81ae9580365c4193bb0fe
wbrev=165b9eded991c9604c072c9f0d8580ec822b023e
[[ $(git -C "$pg" rev-parse "$pgrev^{commit}") == "$pgrev" ]]
[[ $(git -C "$wb" rev-parse HEAD) == "$wbrev" && -z $(git -C "$wb" status --porcelain) ]]
[[ $(go env GOVERSION) == go1.26.12 && $(uname -s) == Linux && $(uname -m) == x86_64 ]]
mkdir -m 700 -- "$3"
dest=$(cd "$3" && pwd -P)
# driver.py puts the server socket in the cluster data directory. dblink uses
# this absolute path in libpq conninfo. Linux sun_path includes a trailing NUL.
socket="$dest/tmp/bt-workbench-xxxxxxxx/.tmp/native/single/data/.s.PGSQL.55633"
[[ "$dest" =~ ^/[a-zA-Z0-9_./-]+$ && ${#socket} -lt 108 ]] || {
  echo "Use a short run directory without spaces or quotes, e.g. /tmp/bt-run" >&2
  exit 2
}
mkdir "$dest/wb" "$dest/lab" "$dest/tmp"
git -C "$pg" -c core.autocrlf=false archive "$pgrev" > "$dest/pg.tar"
git -C "$wb" -c core.autocrlf=false archive "$wbrev" | tar -xf - -C "$dest/wb"
(cd "$wb" && GOWORK=off GOPROXY=off CGO_ENABLED=0 go build -p 4 -trimpath -buildvcs=true -o "$dest/pgworkbench" ./cmd/pgworkbench)
export HOME="$dest" TMPDIR="$dest/tmp"
cd "$HOME"
mkdir lab/patches
cp "$src/../trial.py" "$src/../signal/run_signal.py" "$src/driver.py" "$src/detail.py" "$src/build.sh" lab/
cp "$src/../../snapshot/project.patch" "$src/../signal/patches/compact.patch" "$src"/patches/*.patch lab/patches/
sed 's@tar xf /tmp/pg.tar@tar xf "$HOME/pg.tar"@' "$src/../../snapshot/compile.sh" > compile.sh
bash compile.sh 8
bash lab/build.sh project compact ten six three two one four packed eight xid zero extent horizon lease leasesmall tiny holdten early earlyoid probe fit fitten
sharedir=$(b8/variants/project/bin/pg_config --sharedir)
test -r "$sharedir/extension/dblink.control"
python3 -B "$src/replay.py"
