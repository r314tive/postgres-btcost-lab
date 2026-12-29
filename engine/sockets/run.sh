#!/usr/bin/env bash
# Six allowed Linux CPUs, local disposable clusters only.
set -euo pipefail
export LC_ALL=C
usage() {
    echo 'usage: bash run.sh RULES_RUN SOCKETS_RUN [--controls|--resume]' >&2
    exit 2
}
[[ ( $# == 2 || $# == 3 ) && $EUID -ne 0 ]] || usage
mode=${3:---all}
case "$mode" in --all|--controls|--resume) ;; *) usage ;; esac
src=$(cd "$(dirname "$0")" && pwd -P)
base=$(cd "$1" && pwd -P)
test -f "$base/rules-built"
for f in b8 wb pgworkbench lab/conf/wire.c lab/driver.py; do test -e "$base/$f"; done
if [[ $mode != --resume ]]; then mkdir -m 700 -- "$2"; fi
dest=$(cd "$2" && pwd -P)
socket="$dest/tmp/bt-workbench-xxxxxxxx/.tmp/native/single/data/.s.PGSQL.15633"
[[ "$dest" =~ ^/[a-zA-Z0-9_./-]+$ && ${#socket} -lt 108 ]]
export HOME="$dest" TMPDIR="$dest/tmp"
cd "$HOME"
if [[ $mode != --resume ]]; then
    mkdir tmp lab lab/conf lab/patches
    for f in b8 wb pgworkbench; do ln -s "$base/$f" "$f"; done
    cp "$base"/lab/{trial.py,driver.py,run_signal.py} lab/
    cp "$base"/lab/patches/{native,project,kpool,kfixed}.patch lab/patches/
    cp "$base/lab/conf/wire.c" lab/conf/
    python3 -B "$src/sockets.py" --client lab/conf/sockets.c
    pg="$base/b8/inst"
    hash=$(cat lab/conf/{wire,sockets}.c | sha256sum | cut -d' ' -f1)
    cc -O2 -Wall -Wextra -Werror -std=c99 -I"$pg/include" "-DWIRE_SOURCE=\"$hash\"" \
       lab/conf/sockets.c -L"$pg/lib" -Wl,-rpath,"$pg/lib" -lpq -o lab/conf/sockets
    sha256sum lab/conf/sockets
    sha256sum lab/conf/{sockets,sockets.c,wire.c} lab/*.py lab/patches/*.patch \
        pgworkbench b8/variants/{native,kpool,kfixed}/bin/postgres \
        b8/inst/lib/libpq.so "$src"/{run.sh,launch_sockets.py,sockets.py,inputs.json} \
        "$src/poll.c" "$src/../scaling/scale.c" > inputs.sha256
fi
for f in b8 wb pgworkbench; do test "$f" -ef "$base/$f"; done
cmp "$src/../confidence/wire.c" lab/conf/wire.c
sha256sum -c inputs.sha256
python3 -B "$src/launch_sockets.py" "$mode"
