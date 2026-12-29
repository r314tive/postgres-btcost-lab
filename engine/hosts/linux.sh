#!/usr/bin/env bash
# Build the pinned programs in a new private directory and run the controls.
set -euo pipefail
export LC_ALL=C GOWORK=off GOTOOLCHAIN=local
umask 077
usage() {
    echo 'bash linux.sh NEW_DIRECTORY (--fetch | PG_GIT WB_GIT) [--kind direct|guest|container|unknown] [--cpus LIST] [--round all]' >&2
    exit 2
}
(( $# >= 2 && EUID != 0 )) || usage
here=$(cd "$(dirname "$0")" && pwd -P)
dest=$1
shift
[[ "$dest" =~ ^/[a-zA-Z0-9_./-]+$ && ! -e "$dest" && ! -L "$dest" ]] || usage
if [[ $1 == --fetch ]]; then
    fetch=yes
    shift
else
    (( $# >= 2 )) || usage
    fetch=no
    pg=$(cd "$1" && pwd -P)
    wb=$(cd "$2" && pwd -P)
    shift 2
fi
for exe in cc patch git make bash taskset go python3 tar sha256sum bison flex perl; do
    command -v "$exe" >/dev/null || { echo "Missing $exe" >&2; exit 1; }
done
mkdir -m 700 -- "$dest"
work=$(cd "$dest" && pwd -P)
[[ "$work" =~ ^/[a-zA-Z0-9_./-]+$ && ${#work} -le 35 ]] || usage
(
    cd "$here"
    python3 -B preflight.py "$work" "$@"
)
cpus=$(python3 -B -c 'import json,sys; print(",".join(map(str,json.load(open(sys.argv[1]))["cpus"])))' "$work/preflight.json")
export GOCACHE="$work/.gocache"
if [[ $fetch == yes ]]; then
    export GOMODCACHE="$work/.gomodcache"
    pg="$work/pg.git"
    wb="$work/wb"
    git init -q --bare "$pg"
    git -C "$pg" fetch --no-tags --depth=1 https://github.com/postgres/postgres.git 9a96fa1fb5bb237355a81ae9580365c4193bb0fe
    git init -q "$wb"
    git -C "$wb" fetch --no-tags --depth=1 https://github.com/r314tive/postgres-experiment-workbench.git 165b9eded991c9604c072c9f0d8580ec822b023e
    git -C "$wb" -c core.autocrlf=false checkout --detach FETCH_HEAD
    (cd "$wb" && go mod download)
fi
export GOPROXY=off
(cd "$wb" && go mod verify)
taskset -c "$cpus" bash "$here/../rules/replay.sh" "$pg" "$wb" "$work/r" --build-only
taskset -c "$cpus" bash "$here/../price/run.sh" "$work/r" "$work/q" --controls
taskset -c "$cpus" python3 -B "$here/run.py" "$work/r" "$work/q" "$work/h" "$@"
out="$work/h/samples"
if [[ -d "$out/6" ]]; then
    python3 -B "$here/host_report.py" "$out" --out "$work/tables"
else
    python3 -B "$here/readback.py" "$out/check"
fi
printf 'Records in %s\n' "$out"
