#!/usr/bin/env bash
# On a disposable native Linux host after snapshot/compile.sh 8
set -euo pipefail
export LC_ALL=C
H=$HOME/b8
cd "$H"
test -e ready
mkdir -p variants
if [[ ! -e inst/share/postgresql/extension/dblink.control ]]; then
  make -s -j3 -C src/contrib/dblink install
fi
files=(src/backend/access/nbtree/nbtree.c src/backend/utils/adt/selfuncs.c src/backend/utils/cache/plancache.c)
for name in "$@"; do
  [[ "$name" =~ ^[a-z][a-z0-9_]*$ ]]
  dest="$H/variants/$name"
  test ! -e "$dest"
  tar xf "$HOME/pg.tar" -C src "${files[@]}"
  apply_patch_file() {
    patch --fuzz=0 --batch --no-backup-if-mismatch -s -d src -p1 < "$HOME/lab/patches/$1.patch"
  }
  apply_patch_file project
  if [[ "$name" != project ]]; then apply_patch_file "$name"; fi
  apply_patch_file cache
  (cd src && touch "${files[@]}")
  make -s -C src/src/backend -j4 postgres
  mkdir "$dest"
  cp -a inst/. "$dest/"
  cp src/src/backend/postgres "$dest/bin/postgres"
  sha256sum "$dest/bin/postgres"
  nm -S "$dest/bin/postgres" | awk '/ lab_(slot|marked|xmax|batch_dead)$/{print $2,$4}'
done
