#!/usr/bin/env bash
# Independent clean build. Tests use the same PostgreSQL configuration as native.
set -euo pipefail
export LC_ALL=C
H=$HOME/limited
d=$HOME/lab/conf
files=(src/backend/optimizer/path/indxpath.c src/backend/optimizer/plan/createplan.c src/backend/executor/nodeIndexscan.c src/backend/executor/nodeCustom.c src/include/access/nbtree.h src/backend/access/nbtree/nbtree.c src/backend/access/nbtree/nbtsearch.c)
for name in kbound kcache ksmall kline; do
    if test -f "$HOME/lab/patches/$name.patch"; then continue; fi
    if ! test -d "$H/src"; then
        mkdir -p "$H/src"
        cd "$H/src"
        tar xf "$HOME/pg.tar"
    fi
    cd "$H/src"
    tar xf "$HOME/pg.tar" "${files[@]}"
    patch --fuzz=0 --batch --no-backup-if-mismatch -s -p1 < "$d/patches/$name.patch"
    touch "${files[@]}"
    if ! test -f "$H/assembled"; then
        ./configure --prefix="$HOME/b8/inst" --without-icu --without-llvm --with-blocksize=8 CFLAGS="-O1 -g0" >../configure.log 2>&1
        make -s -j5
        touch "$H/assembled"
    else
        make -s -C src/backend -j4 postgres
    fi
    cp -a "$HOME/b8/inst" "$HOME/b8/variants/$name"
    cp src/backend/postgres "$HOME/b8/variants/$name/bin/"
    cp "$d/patches/$name.patch" "$HOME/lab/patches/$name.patch"
    sha256sum src/backend/postgres
done
