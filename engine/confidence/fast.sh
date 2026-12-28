#!/usr/bin/env bash
# Same C policy as kproof. The parent forwards slots from the real scans.
set -euo pipefail
cd "$HOME/b8"
name=$1
case "$name" in
    kfast) table=model.h ;;
    ksimple) table=simple.h ;;
    kauto) table=model.h ;;
    *) exit 2 ;;
esac
test ! -e "variants/$name"
d=$HOME/lab/conf
files=(src/backend/optimizer/path/indxpath.c src/backend/optimizer/plan/createplan.c src/backend/executor/nodeIndexscan.c src/backend/executor/nodeCustom.c)
tar xf "$HOME/pg.tar" -C src "${files[@]}"
set -- "${files[@]}"
cat "$d/paths.c" >> "src/$1"
sed -i '/plan = create_plan_recurse(root, best_path, CP_EXACT_TLIST);/a\	plan = lab_dispatch_plan(root, plan);' "src/$2"
sed -i '/^#include "postgres.h"/a #include "nodes/pathnodes.h"\n#include "nodes/plannodes.h"\nstatic Plan *lab_dispatch_plan(PlannerInfo *, Plan *);' "src/$2"
echo '#define K_MODE 5' >> "src/$2"
if [[ $name == kauto ]]; then
    # Leave ordinary custom plans with bound values untouched.
    sed 's/plan_cache_mode != PLAN_CACHE_MODE_FORCE_GENERIC_PLAN/(plan_cache_mode == PLAN_CACHE_MODE_FORCE_CUSTOM_PLAN || root->glob->boundParams != NULL)/' "$d/guardplan.c" >> "src/$2"
else
    cat "$d/guardplan.c" >> "src/$2"
fi
echo '#define K_MODE 5' >> "src/$3"
cat "$d/$table" >> "src/$3"
sed 's/return ExecClearTuple(css->ss.ps.ps_ResultTupleSlot);/return NULL;/' "$d/proofexec.c" >> "src/$3"
sed -i "/css->ss.ps.ExecProcNode = ExecCustomScan;/r $d/light.inc" "src/$4"
grep -q lab_dispatch_methods "src/$4"
make -s -C src/src/backend -j4 postgres
cp -a inst "variants/$name"
cp src/src/backend/postgres "variants/$name/bin/"
sha256sum "variants/$name/bin/postgres"
for f in "${files[@]}"; do
  tar -xOf "$HOME/pg.tar" "$f" | diff -u --label "a/$f" --label "b/$f" - "src/$f" || test $? = 1
done > "$HOME/lab/patches/$name.patch"
