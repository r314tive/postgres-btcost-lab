#!/usr/bin/env bash
# Run only against the private unpacked tree created by snapshot/compile.sh.
set -euo pipefail
export LC_ALL=C
H=$HOME/b8
cd "$H"
test -e ready
mkdir -p variants
files=(src/backend/access/nbtree/{nbtree,nbtreadpage}.c src/backend/access/heap/heapam_indexscan.c src/backend/utils/adt/selfuncs.c)
for name in "$@"; do
  case "$name" in project|trace|pulse|guard|proxy|compact|seen) ;; *) exit 2 ;; esac
  dest="$H/variants/$name"
  test ! -e "$dest"
  tar xf /tmp/pg.tar -C src "${files[@]}"
  if [[ "$name" == seen ]]; then
    patch --fuzz=0 --batch --no-backup-if-mismatch -s -d src -p1 < "$HOME/lab/patches/seen.patch"
  else
    patch --fuzz=0 --batch --no-backup-if-mismatch -s -d src -p1 < "$HOME/lab/patches/project.patch"
    if [[ "$name" != project ]]; then
      patch --fuzz=0 --batch --no-backup-if-mismatch -s -d src -p1 < "$HOME/lab/patches/$name.patch"
    fi
  fi
  # Restore timestamps explicitly after unpacking old source files.
  (cd src && touch "${files[@]}")
  make -s -C src/src/backend -j4 postgres
  mkdir "$dest"
  cp -a inst/. "$dest/"
  cp src/src/backend/postgres "$dest/bin/postgres"
  "$dest/bin/postgres" --version
  sha256sum "$dest/bin/postgres"
done
