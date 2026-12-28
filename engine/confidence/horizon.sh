#!/usr/bin/env bash
set -euo pipefail
pg=$HOME/b8/inst
cd "$HOME/lab/conf"
src=$(cat wire.c horizon.c | sha256sum | cut -d' ' -f1)
cc -O2 -Wall -Wextra -Werror -std=c99 -I"$pg/include" "-DWIRE_SOURCE=\"$src\"" horizon.c -L"$pg/lib" -Wl,-rpath,"$pg/lib" -lpq -o horizon
sha256sum horizon
echo "$src"
cd "$HOME"
python3 lab/driver.py khorizon 197635 4 15633 native kcache kpool kplus
