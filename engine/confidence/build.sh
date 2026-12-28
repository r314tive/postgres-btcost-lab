#!/usr/bin/env bash
# Build from the original PG tree and an already compiled 8k baseline.
set -euo pipefail
cd "$HOME/b8"
name=$1
case "$name" in
    kpilot) mode=1;;
    khint) mode=2;;
    kgate) mode=3;;
    kstock) mode=4;;
    *) exit 2;;
esac
test ! -e "variants/$name"
d=$HOME/lab/conf
files=(src/backend/optimizer/path/indxpath.c src/backend/optimizer/plan/createplan.c src/backend/executor/nodeIndexscan.c)
clean=(src/backend/access/nbtree/nbtree.c src/backend/utils/adt/selfuncs.c src/backend/utils/cache/plancache.c)
tar xf "$HOME/pg.tar" -C src "${files[@]}" "${clean[@]}"
touch "${clean[@]/#/src/}"
set -- "${files[@]}"
cat "$d/paths.c" >> "src/$1"
sed -i '/plan = create_plan_recurse(root, best_path, CP_EXACT_TLIST);/a\	plan = lab_dispatch_plan(root, plan);' "src/$2"
sed -i '/^#include "postgres.h"/a #include "nodes/pathnodes.h"\n#include "nodes/plannodes.h"\nstatic Plan *lab_dispatch_plan(PlannerInfo *, Plan *);' "src/$2"
echo "#define K_MODE $mode" >> "src/$2"
cat "$d/plan.c" >> "src/$2"
echo "#define K_MODE $mode" >> "src/$3"
if [ "$mode" = 3 ]; then cat "$d/model.h" >> "src/$3"; fi
cat "$d/exec.c" >> "src/$3"
make -s -C src/src/backend -j4 postgres
cp -a inst "variants/$name"
cp src/src/backend/postgres "variants/$name/bin/"
sha256sum "variants/$name/bin/postgres"
for f in "${files[@]}"; do
  tar -xOf "$HOME/pg.tar" "$f" | diff -u --label "a/$f" --label "b/$f" - "src/$f" || test $? = 1
done > "$HOME/lab/patches/$name.patch"
