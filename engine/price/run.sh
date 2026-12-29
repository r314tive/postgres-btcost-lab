#!/usr/bin/env bash
# Build the price diagnostic in a copy. Do not change any original server.
set -euo pipefail
export LC_ALL=C
usage() {
    echo 'usage: bash run.sh RULES_RUN PRICE_RUN [--controls|--resume]' >&2
    exit 2
}
[[ ( $# == 2 || $# == 3 ) && $EUID -ne 0 ]] || usage
mode=${3:---all}
case "$mode" in --all|--controls|--resume) ;; *) usage ;; esac
src=$(cd "$(dirname "$0")" && pwd -P)
base=$(cd "$1" && pwd -P)
test -f "$base/rules-built"
for f in b8/src b8/variants/kfixed wb pgworkbench pg.tar lab/conf/wire.c; do test -e "$base/$f"; done
if [[ $mode != --resume ]]; then mkdir -m 700 -- "$2"; fi
dest=$(cd "$2" && pwd -P)
socket="$dest/tmp/bt-workbench-xxxxxxxx/.tmp/native/single/data/.s.PGSQL.15633"
[[ "$dest" =~ ^/[a-zA-Z0-9_./-]+$ && ${#socket} -lt 108 ]]
export HOME="$dest" TMPDIR="$dest/tmp"
cd "$HOME"
if [[ $mode != --resume ]]; then
    mkdir tmp lab lab/conf lab/patches b8 b8/variants
    for f in wb pgworkbench b8/variants/kfixed; do ln -s "$base/$f" "$f"; done
    cp "$base"/lab/{trial.py,driver.py,run_signal.py} lab/
    cp "$base"/lab/patches/{project,kfixed}.patch lab/patches/
    cp "$base/lab/conf/wire.c" "$src/price.c" lab/conf/
    python3 -B "$src/make_known.py" lab/patches/kknown.patch
    cp -a "$base/b8/src" b8/src
    (
        cd b8/src
        mapfile -t files < <(sed -n 's|^--- a/||p' "$HOME/lab/patches/kknown.patch")
        [[ ${#files[@]} == 8 ]]
        tar xf "$base/pg.tar" "${files[@]}"
        patch --fuzz=0 --batch --no-backup-if-mismatch -s -p1 < "$HOME/lab/patches/kknown.patch"
        touch "${files[@]}"
        make -s -C src/backend -j4 postgres
    )
    cp -a "$base/b8/inst" b8/variants/kknown
    cp b8/src/src/backend/postgres b8/variants/kknown/bin/postgres
    grep -aq 'path differs from the recorded choice' b8/variants/kknown/bin/postgres
    pg="$base/b8/inst"
    hash=$(cat lab/conf/{wire,price}.c | sha256sum | cut -d' ' -f1)
    cc -O2 -Wall -Wextra -Werror -std=c99 -I"$pg/include" "-DWIRE_SOURCE=\"$hash\"" \
       lab/conf/price.c -L"$pg/lib" -Wl,-rpath,"$pg/lib" -lpq -o lab/conf/price
    sha256sum lab/conf/price b8/variants/{kfixed,kknown}/bin/postgres
    sha256sum lab/conf/{price,price.c,wire.c} lab/*.py lab/patches/*.patch \
        pgworkbench b8/variants/{kfixed,kknown}/bin/postgres \
        "$pg/lib/libpq.so" "$src"/{run.sh,launch_price.py,fixture.py,inputs.json,known.c,make_known.py} \
        > inputs.sha256
fi
for f in wb pgworkbench b8/variants/kfixed; do test "$f" -ef "$base/$f"; done
cmp "$src/price.c" lab/conf/price.c
sha256sum -c inputs.sha256
python3 -B "$src/launch_price.py" "$mode"
