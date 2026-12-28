#!/usr/bin/env bash
# Clean build with assertions for the AM-internal cancellation and multi-key cache.
set -euo pipefail
export LC_ALL=C
H=$HOME/checklimit
if ! test -f "$H/assembled"; then
    mkdir "$H"
    mkdir "$H/src"
    cd "$H/src"
    tar xf "$HOME/pg.tar"
    patch --fuzz=0 --batch --no-backup-if-mismatch -s -p1 < "$HOME/lab/patches/kcache.patch"
    ./configure --prefix="$H/inst" --without-icu --without-llvm --enable-cassert CFLAGS="-O1 -g0" >../configure.log 2>&1
    make -s -j5
    make -s -j4 install
    for tool in dblink amcheck pgstattuple pageinspect; do make -s -C "contrib/$tool" -j3 install; done
    cp -a "$H/inst" "$HOME/b8/variants/kcacheassert"
    cp "$HOME/lab/patches/kcache.patch" "$HOME/lab/patches/kcacheassert.patch"
    sha256sum "$H/inst/bin/postgres"
    touch "$H/assembled"
fi
cd "$HOME"
python3 lab/driver.py klimitassert 7159781 1 15633 kcacheassert
python3 lab/driver.py kprotocolcheck 94471 1 15633 kcacheassert
make -s -j3 -C "$H/src/src/test/regress" check >"$H/limit.tap" 2>&1
tail -6 "$H/limit.tap"
