#!/usr/bin/env bash
# Use a clean 8 KiB PostgreSQL source and installation from the lab.
set -euo pipefail
export LC_ALL=C
cd "$HOME"
test -e b8/ready
mkdir -p b8/variants lab/patches
for module in dblink amcheck pgstattuple pageinspect; do
    make -s -C b8/src/contrib/"$module" -j3 install
done
test ! -e b8/variants/native
cp -a b8/inst b8/variants/native
: >lab/patches/native.patch
files=(src/backend/optimizer/path/indxpath.c src/backend/optimizer/plan/createplan.c
       src/backend/executor/nodeIndexscan.c src/backend/executor/nodeCustom.c
       src/include/access/nbtree.h src/backend/access/nbtree/nbtree.c
       src/backend/access/nbtree/nbtsearch.c src/backend/access/index/batchscan.c)
for b in kpool kplus kfixed klinear; do
    cd "$HOME/b8/src"
    tar xf "$HOME/pg.tar" "${files[@]}"
    patch --fuzz=0 --batch --no-backup-if-mismatch -s -p1 < "$HOME/lab/patches/$b.patch"
    touch "${files[@]}"
    make -s -C src/backend -j4 postgres
    cp -a "$HOME/b8/inst" "$HOME/b8/variants/$b"
    cp src/backend/postgres "$HOME/b8/variants/$b/bin/"
    sha256sum src/backend/postgres
done
cd "$HOME/lab/conf"
bash makeperf.sh
pg=$HOME/b8/inst
src=$(cat wire.c horizon.c | sha256sum | cut -d' ' -f1)
cc -O2 -Wall -Wextra -Werror -std=c99 -I"$pg/include" "-DWIRE_SOURCE=\"$src\"" horizon.c -L"$pg/lib" -Wl,-rpath,"$pg/lib" -lpq -o horizon
sha256sum horizon
cd "$HOME"
sha256sum b8/variants/*/bin/postgres
touch rules-built
