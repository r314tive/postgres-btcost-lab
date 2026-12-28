set -eu
cd "$HOME/b8"
files="src/backend/optimizer/path/indxpath.c src/backend/optimizer/plan/createplan.c src/backend/executor/nodeIndexscan.c"
tar xf "$HOME/pg.tar" -C src $files
set -- $files
cat ~/lab/paths.c >> src/$1
sed -i '/plan = create_plan_recurse(root, best_path, CP_EXACT_TLIST);/a\	plan = lab_dispatch_plan(root, plan);' src/$2
sed -i '/^#include "postgres.h"/a #include "nodes/pathnodes.h"\n#include "nodes/plannodes.h"\nstatic Plan *lab_dispatch_plan(PlannerInfo *, Plan *);' src/$2
cat ~/lab/plan.c >> src/$2
echo "#define LAB_MODE 2
#define LAB_LIMIT 1" >> src/$3
cat ~/lab/exec.c >> src/$3
make -s -C src/src/backend -j4 postgres
cp -a variants/compact variants/countprobe
cp src/src/backend/postgres variants/countprobe/bin/
