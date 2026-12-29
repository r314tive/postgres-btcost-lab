#!/usr/bin/env bash
# Use the four existing installations. No PostgreSQL source changes.
set -euo pipefail
export LC_ALL=C
usage() {
    echo 'usage: bash run.sh RULES_RUN PRICE_RUN ROTATION_RUN [--controls|--resume]' >&2
    exit 2
}
[[ ( $# == 3 || $# == 4 ) && $EUID -ne 0 ]] || usage
mode=${4:---all}
case "$mode" in --all|--controls|--resume) ;; *) usage ;; esac
src=$(cd "$(dirname "$0")" && pwd -P)
base=$(cd "$1" && pwd -P)
priced=$(cd "$2" && pwd -P)
test -f "$base/rules-built"
test -f "$priced/lab/results/qcheck/complete"
test "$priced/b8/variants/kfixed" -ef "$base/b8/variants/kfixed"
if [[ $mode != --resume ]]; then mkdir -m 700 -- "$3"; fi
dest=$(cd "$3" && pwd -P)
socket="$dest/tmp/bt-workbench-xxxxxxxx/.tmp/native/single/data/.s.PGSQL.15633"
[[ "$dest" =~ ^/[a-zA-Z0-9_./-]+$ && ${#socket} -lt 108 ]]
export HOME="$dest" TMPDIR="$dest/tmp"
cd "$HOME"
if [[ $mode != --resume ]]; then
    mkdir tmp lab lab/conf lab/patches b8 b8/variants
    for f in wb pgworkbench b8/variants/{native,kpool,kfixed}; do ln -s "$base/$f" "$f"; done
    ln -s "$priced/b8/variants/kknown" b8/variants/kknown
    cp "$base"/lab/{trial.py,driver.py,run_signal.py} lab/
    cp "$base"/lab/patches/{native,project,kpool,kfixed}.patch lab/patches/
    cp "$priced/lab/patches/kknown.patch" lab/patches/
    cp "$base/lab/conf/wire.c" lab/conf/
    python3 -B "$src/rotation.py" --client lab/conf/rotate.c
    pg="$base/b8/inst"
    hash=$(cat lab/conf/{wire,rotate}.c | sha256sum | cut -d' ' -f1)
    cc -O2 -Wall -Wextra -Werror -std=c99 -I"$pg/include" "-DWIRE_SOURCE=\"$hash\"" \
       lab/conf/rotate.c -L"$pg/lib" -Wl,-rpath,"$pg/lib" -lpq -o lab/conf/rotate
    sha256sum lab/conf/rotate
    sha256sum lab/conf/{rotate,rotate.c,wire.c} lab/*.py lab/patches/*.patch \
        pgworkbench b8/variants/{native,kpool,kfixed,kknown}/bin/postgres \
        "$pg/lib/libpq.so" "$src"/{run.sh,launch_rotate.py,rotation.py,inputs.json} \
        "$src/../price"/{fixture.py,price.c,known.c,make_known.py} > inputs.sha256
fi
for f in wb pgworkbench b8/variants/{native,kpool,kfixed}; do test "$f" -ef "$base/$f"; done
test b8/variants/kknown -ef "$priced/b8/variants/kknown"
cmp "$src/../confidence/wire.c" lab/conf/wire.c
sha256sum -c inputs.sha256
python3 -B "$src/launch_rotate.py" "$mode"
