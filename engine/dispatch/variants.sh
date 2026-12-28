set -eu
cd "$HOME/b8"
files="src/backend/optimizer/path/indxpath.c src/backend/optimizer/plan/createplan.c src/backend/executor/nodeIndexscan.c"
tar xf "$HOME/pg.tar" -C src $files
name=$1
case "$name" in
fixedu) mode=0;; fixedv) mode=1;; plain) mode=2;; mcv) mode=5;; *) exit 2;; esac
test ! -e variants/$name
tar xf "$HOME/pg.tar" -C src src/backend/utils/cache/plancache.c
touch src/src/backend/utils/cache/plancache.c
set -- $files
cat ~/lab/paths.c >> src/$1
sed -i '/plan = create_plan_recurse(root, best_path, CP_EXACT_TLIST);/a\	plan = lab_dispatch_plan(root, plan);' src/$2
sed -i '/^#include "postgres.h"/a #include "nodes/pathnodes.h"\n#include "nodes/plannodes.h"\nstatic Plan *lab_dispatch_plan(PlannerInfo *, Plan *);' src/$2
echo "#define LAB_MODE $mode" >> src/$2
cat ~/lab/plan.c >> src/$2
echo "#define LAB_MODE $mode
#define LAB_LIMIT 1" >> src/$3
cat ~/lab/exec.c >> src/$3
make -s -C src/src/backend -j4 postgres
cp -a variants/compact variants/$name
cp src/src/backend/postgres variants/$name/bin/
sha256sum variants/$name/bin/postgres
for f in $files; do tar -xOf "$HOME/pg.tar" "$f" | diff -u - "src/$f" || test $? = 1; done > ~/lab/patches/$name.patch
