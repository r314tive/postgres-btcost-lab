#!/usr/bin/env bash
# No timing numbers from the tracing builds.
set -euo pipefail
export LC_ALL=C
H=$HOME/limited
d=$HOME/lab/conf
test -e "$H/assembled"
files=(src/backend/optimizer/path/indxpath.c src/backend/optimizer/plan/createplan.c src/backend/executor/nodeIndexscan.c src/backend/executor/nodeCustom.c src/include/access/nbtree.h src/backend/access/nbtree/nbtree.c src/backend/access/nbtree/nbtsearch.c src/backend/access/nbtree/nbtreadpage.c)
for name in kmap kmapcap; do
    if test -f "$HOME/lab/patches/$name.patch"; then continue; fi
    cd "$H/src"
    tar xf "$HOME/pg.tar" "${files[@]}"
    patch --fuzz=0 --batch --no-backup-if-mismatch -s -p1 < "$d/patches/$name.patch"
    touch "${files[@]}"
    make -s -C src/backend -j4 postgres
    cp -a "$HOME/b8/inst" "$HOME/b8/variants/$name"
    cp src/backend/postgres "$HOME/b8/variants/$name/bin/"
    cp "$d/patches/$name.patch" "$HOME/lab/patches/$name.patch"
    sha256sum src/backend/postgres
done
cd "$HOME"
python3 lab/driver.py kleaves 142857 1 15633 kmap kmapcap
