#!/usr/bin/env bash
# Use five servers from the single-reader replay. No other profiles or databases.
set -euo pipefail
export LC_ALL=C
[[ $# == 2 && $EUID -ne 0 ]] || { echo "usage: bash run.sh RULES_RUN NEW_READERS_RUN" >&2; exit 2; }
src=$(cd "$(dirname "$0")" && pwd -P)
base=$(cd "$1" && pwd -P)
test -f "$base/rules-built"
for f in b8 wb pgworkbench lab/conf/wire.c lab/driver.py; do test -e "$base/$f"; done
mkdir -m 700 -- "$2"
dest=$(cd "$2" && pwd -P)
socket="$dest/tmp/bt-workbench-xxxxxxxx/.tmp/native/single/data/.s.PGSQL.15633"
[[ "$dest" =~ ^/[a-zA-Z0-9_./-]+$ && ${#socket} -lt 108 ]]
export HOME="$dest" TMPDIR="$dest/tmp"
cd "$HOME"
mkdir tmp lab lab/conf lab/patches
for f in b8 wb pgworkbench; do ln -s "$base/$f" "$f"; done
cp "$base"/lab/{trial.py,driver.py,run_signal.py} lab/
cp "$base"/lab/patches/{native,project,kpool,kfixed,kplus,klinear}.patch lab/patches/
cp "$base/lab/conf/wire.c" "$src/readers.c" lab/conf/
python3 -B "$src/prepare.py" "$HOME/lab"
pg="$base/b8/inst"
hash=$(cat lab/conf/{wire,readers}.c | sha256sum | cut -d' ' -f1)
cc -O2 -Wall -Wextra -Werror -std=c99 -I"$pg/include" "-DWIRE_SOURCE=\"$hash\"" \
   lab/conf/readers.c -L"$pg/lib" -Wl,-rpath,"$pg/lib" -lpq -o lab/conf/readers
sha256sum lab/conf/readers
builds=(native kpool kfixed kplus klinear)
python3 -B lab/driver.py ctest 291201 1 15633 "${builds[@]}"
python3 -B "$src/check.py" --controls "$HOME/lab"
python3 -B lab/driver.py cfirst 291203 2 15633 "${builds[@]}"
python3 -B lab/driver.py csecond 291207 2 15633 "${builds[@]}"
python3 -B lab/driver.py cthird 291211 2 15633 "${builds[@]}"
python3 -B "$src/check.py" "$HOME/analysis" --lab "$HOME/lab"
