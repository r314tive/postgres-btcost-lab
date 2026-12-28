#!/usr/bin/env bash
# Use only a disposable PostgreSQL build tree prepared with snapshot/compile.sh.
set -euo pipefail
export LC_ALL=C
H=$HOME/b8
cd "$H"
test -e ready
test -x bins/base
# Restore this single translation unit before each variant. Other diffs are rejected.
for build in "$@"; do
  [[ "$build" =~ ^[a-z][a-z0-9_]{0,20}$ ]] || exit 2
  dest="$H/variants/$build"
  mkdir -p "$H/variants"
  test ! -e "$dest"
  if [[ "$build" != base ]]; then
    file="$HOME/lab/patches/$build.patch"
    test "$(grep -c '^--- ' "$file")" = 1
    test "$(grep -c '^+++ ' "$file")" = 1
    grep -Eq '^--- a/src/backend/utils/adt/selfuncs[.]c([[:space:]]|$)' "$file"
    grep -Eq '^\+\+\+ b/src/backend/utils/adt/selfuncs[.]c([[:space:]]|$)' "$file"
    cp original.c src/src/backend/utils/adt/selfuncs.c
    patch --batch --fuzz=0 --no-backup-if-mismatch -s -d src -p1 < "$file"
    make -s -C src/src/backend -j3 postgres
    cp src/src/backend/postgres "bins/$build"
  fi
  mkdir "$dest"
  cp -a inst/. "$dest/"
  cp "bins/$build" "$dest/bin/postgres"
  "$dest/bin/postgres" --version
  sha256sum "$dest/bin/postgres"
done
