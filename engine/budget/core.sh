#!/usr/bin/env bash
# Check the ten-byte build without the LABGEN diagnostic.
set -euo pipefail
export LC_ALL=C
cd "$HOME/b8"
files=(src/backend/access/nbtree/nbtree.c src/backend/utils/adt/selfuncs.c src/backend/utils/cache/plancache.c)
tar xf "$HOME/pg.tar" -C src "${files[@]}"
patch --fuzz=0 --batch --no-backup-if-mismatch -s -d src -p1 < "$HOME/lab/ten-on-postgres.patch"
cd src
touch "${files[@]}"
make -s -C src/backend -j3 postgres
sha256sum src/backend/postgres
nm -S src/backend/postgres | awk '/ lab_slot$/{print $2,$4}'
make -s -j3 -C src/test/regress check
