#!/usr/bin/env bash
# Independent clean source, assertions on. These records are correctness checks only.
set -euo pipefail
export LC_ALL=C
H=$HOME/assertpg
if ! test -f "$H/assembled"; then
    mkdir "$H"
    mkdir "$H/src"
    cd "$H/src"
    tar xf "$HOME/pg.tar"
    patch --fuzz=0 --batch --no-backup-if-mismatch -s -p1 < "$HOME/lab/patches/kproof.patch"
    ./configure --prefix="$H/inst" --without-icu --without-llvm --enable-cassert CFLAGS="-O1 -g0" >../configure.log 2>&1
    make -s -j5
    make -s -j4 install
    for tool in dblink amcheck pgstattuple pageinspect; do make -s -C "contrib/$tool" -j3 install; done
    cp -a "$H/inst" "$HOME/b8/variants/kassert"
    cp "$HOME/lab/patches/kproof.patch" "$HOME/lab/patches/kassert.patch"
    sha256sum "$H/inst/bin/postgres"
    touch "$H/assembled"
fi
cd "$HOME"
python3 lab/driver.py kassertions 25134 1 15633 kassert
make -s -j3 -C "$H/src/src/test/regress" check >"$H/core.tap" 2>&1
tail -6 "$H/core.tap"
