#!/usr/bin/env bash
set -euo pipefail
pg=$HOME/b8/inst
cd "$HOME/lab/conf"
src=$(cat wire.c phase.c phaseclient.c | sha256sum | cut -d' ' -f1)
cc -O2 -Wall -Werror -fPIC -shared -I"$("$pg/bin/pg_config" --includedir-server)" phase.c -o btphases.so
cc -O2 -Wall -Wextra -Werror -std=c99 -I"$pg/include" "-DWIRE_SOURCE=\"$src\"" "-DPHASE_PATH=\"$PWD/btphases\"" phaseclient.c -L"$pg/lib" -Wl,-rpath,"$pg/lib" -lpq -o phaseclient
sha256sum phaseclient btphases.so
echo "$src"
