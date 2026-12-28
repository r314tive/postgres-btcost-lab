#!/usr/bin/env bash
# Run only on a fresh isolated Linux host with a disposable HOME.
set -euo pipefail
export LC_ALL=C
[[ $# == 3 && $EUID -ne 0 ]] || { echo "usage: bash replay.sh PG_GIT WB_GIT NEW_RUN_DIRECTORY" >&2; exit 2; }
src=$(cd "$(dirname "$0")" && pwd -P)
pg=$(cd "$1" && pwd -P)
wb=$(cd "$2" && pwd -P)
pgrev=9a96fa1fb5bb237355a81ae9580365c4193bb0fe
wbrev=165b9eded991c9604c072c9f0d8580ec822b023e
[[ $(git -C "$pg" rev-parse "$pgrev^{commit}") == "$pgrev" ]]
[[ $(git -C "$wb" rev-parse HEAD) == "$wbrev" && -z $(git -C "$wb" status --porcelain) ]]
mkdir -m 700 -- "$3"
dest=$(cd "$3" && pwd -P)
socket="$dest/tmp/bt-workbench-xxxxxxxx/.tmp/native/single/data/.s.PGSQL.15633"
[[ "$dest" =~ ^/[a-zA-Z0-9_./-]+$ && ${#socket} -lt 108 ]]
mkdir "$dest/wb" "$dest/lab" "$dest/tmp"
git -C "$pg" -c core.autocrlf=false archive "$pgrev" > "$dest/pg.tar"
git -C "$wb" -c core.autocrlf=false archive "$wbrev" | tar -xf - -C "$dest/wb"
(cd "$wb" && GOWORK=off GOPROXY=off CGO_ENABLED=0 go build -p 4 -trimpath -buildvcs=true -o "$dest/pgworkbench" ./cmd/pgworkbench)
export HOME="$dest" TMPDIR="$dest/tmp"
cd "$HOME"
mkdir lab/patches lab/conf
cp "$src/../trial.py" "$src/../signal/run_signal.py" "$src/../budget/driver.py" lab/
cp "$src/../../snapshot/project.patch" lab/patches/
cp "$src"/*.c "$src"/*.sh "$src"/*.inc "$src"/*.h lab/conf/
sed 's@tar xf /tmp/pg.tar@tar xf "$HOME/pg.tar"@' "$src/../../snapshot/compile.sh" > compile.sh
bash compile.sh 8
bash lab/conf/layout.sh > lab/layout.json
for tool in dblink pageinspect pgstattuple amcheck; do make -s -C b8/src/contrib/$tool -j3 install; done
touch kext.ok
mkdir b8/variants
cp -a b8/inst b8/variants/native
: >lab/patches/native.patch
for v in kpilot khint kstock kgate; do bash lab/conf/build.sh "$v"; done
bash lab/conf/guard.sh kguard
# Replay the frozen decision table, regardless of machine-dependent training times.
tar -xzf "$src/runs.tar.gz" sql
for stage in ncheck ksmoke ktrain klife kvalid kstress kold kaudit kfollow kcounter kchange ktx kspot kproofset kpair kpages ksweep kverify kcross kstream kassertions kchecks kmixed kheld kfastassert kwarm kwire ksparse klimitchecks klimitassert kcapreplay klimit kmany kwirelimit kprotocolcheck kleaves kfrontier kwireedge kphase kdiff kpoolcheck kplusassert kpoolerror kperftest kmechanism kperf kpristine kobserve kheap khorizon; do
    cp -a "sql/$stage" "lab/$stage"
    (cd "lab/$stage" && sha256sum *.sql > SHA256SUMS)
done
python3 lab/driver.py ncheck 901 1 15633 native
python3 lab/driver.py ksmoke 392 1 15633 kpilot
python3 lab/driver.py ktrain 19953 2 15633 native kpilot
python3 lab/driver.py klife 3171 1 15633 native khint kstock kpilot
bash lab/conf/queue.sh
bash lab/conf/follow.sh
bash lab/conf/pair.sh
bash lab/conf/debug.sh
bash lab/conf/series.sh
bash lab/conf/phases.sh
bash lab/conf/diff.sh
bash lab/conf/fastassert.sh
mkdir lab/conf/patches
cp "$src/patches/kbound.patch" "$src/patches/kcache.patch" "$src/patches/kmap.patch" "$src/patches/kmapcap.patch" "$src/patches/ksmall.patch" "$src/patches/kline.patch" lab/conf/patches/
bash lab/conf/limits.sh
bash lab/conf/limitassert.sh
bash lab/conf/leaves.sh
cp "$src/patches/kpool.patch" "$src/patches/kplus.patch" lab/conf/patches/
bash lab/conf/poolruns.sh
bash lab/conf/observer.sh
bash lab/conf/horizon.sh
