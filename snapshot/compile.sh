set -euo pipefail
export LC_ALL=C
H=$HOME/b$1
mkdir -p "$H/src"
cd "$H/src"
if [[ ! -x configure ]]; then tar xf /tmp/pg.tar; fi
./configure --prefix="$H/inst" --without-icu --without-llvm --with-blocksize="$1" CFLAGS="-O1 -g0" >../configure.log 2>&1
make -s -j5
make -s -j4 install
cp src/backend/utils/adt/selfuncs.c "$H/original.c"
mkdir -p "$H/bins"
cp "$H/inst/bin/postgres" "$H/bins/base"
"$H/inst/bin/postgres" --version
touch "$H/ready"
