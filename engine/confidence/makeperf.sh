#!/usr/bin/env bash
set -euo pipefail
pg=$HOME/b8/inst
cd "$HOME/lab/conf"
src=$(cat wire.c perf.c | sha256sum | cut -d' ' -f1)
cc -O2 -Wall -Wextra -Werror -std=c99 -I"$pg/include" "-DWIRE_SOURCE=\"$src\"" perf.c -L"$pg/lib" -Wl,-rpath,"$pg/lib" -lpq -o perf
sha256sum perf
echo "$src"
