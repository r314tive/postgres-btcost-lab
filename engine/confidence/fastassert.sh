#!/usr/bin/env bash
# Apply and test the auto-enabled version on the independent --enable-cassert tree.
set -euo pipefail
export LC_ALL=C
H=$HOME/assertpg
test -f "$H/assembled"
test -s "$HOME/lab/patches/kauto.patch"
if ! test -f "$H/auto-built"; then
    cd "$H/src"
    files=(src/backend/optimizer/path/indxpath.c src/backend/optimizer/plan/createplan.c src/backend/executor/nodeIndexscan.c src/backend/executor/nodeCustom.c)
    tar xf "$HOME/pg.tar" "${files[@]}"
    patch --fuzz=0 --batch --no-backup-if-mismatch -s -p1 < "$HOME/lab/patches/kauto.patch"
    touch "${files[@]}"
    make -s -C src/backend -j4 postgres
    cp -a "$H/inst" "$HOME/b8/variants/kautoassert"
    cp src/backend/postgres "$HOME/b8/variants/kautoassert/bin/"
    cp "$HOME/lab/patches/kauto.patch" "$HOME/lab/patches/kautoassert.patch"
    sha256sum src/backend/postgres
    touch "$H/auto-built"
fi
cd "$HOME"
python3 lab/driver.py kfastassert 901548 1 15633 kautoassert
make -s -j3 -C "$H/src/src/test/regress" check >"$H/auto.tap" 2>&1
tail -6 "$H/auto.tap"
