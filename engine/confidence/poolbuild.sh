#!/usr/bin/env bash
# Run only after leaves.sh and limitassert.sh, on their configured source trees.
set -euo pipefail
export LC_ALL=C
d="$HOME/lab/conf"
files=(src/backend/optimizer/path/indxpath.c src/backend/optimizer/plan/createplan.c src/backend/executor/nodeIndexscan.c src/backend/executor/nodeCustom.c src/include/access/nbtree.h src/backend/access/nbtree/nbtree.c src/backend/access/nbtree/nbtsearch.c src/backend/access/nbtree/nbtreadpage.c src/backend/access/index/batchscan.c)
test -e "$HOME/lab/results/kleaves/complete"
test -e "$HOME/lab/results/klimitassert/complete"
for name in kpool kplus kplusassert; do
    if test -f "$HOME/lab/patches/$name.patch"; then continue; fi
    tree="$HOME/limited"
    pg="$HOME/b8/inst"
    patchname="$name"
    if test "$name" = kplusassert; then
        tree="$HOME/checklimit"
        pg="$tree/inst"
        patchname=kplus
    fi
    test -e "$tree/assembled"
    cd "$tree/src"
    tar xf "$HOME/pg.tar" "${files[@]}"
    patch --fuzz=0 --batch --no-backup-if-mismatch -s -p1 < "$d/patches/$patchname.patch"
    touch "${files[@]}"
    make -s -C src/backend -j4 postgres
    cp -a "$pg" "$HOME/b8/variants/$name"
    cp src/backend/postgres "$HOME/b8/variants/$name/bin/"
    cp "$d/patches/$patchname.patch" "$HOME/lab/patches/$name.patch"
    sha256sum src/backend/postgres
done
