#!/usr/bin/env bash
set -euo pipefail
pg=$HOME/b8/inst
cd "$HOME/lab/conf"
src=$(sha256sum layout.c | cut -d' ' -f1)
cc -O2 -Wall -Werror -I"$("$pg/bin/pg_config" --includedir-server)" layout.c -o layout
printf '{"source":"%s","clean":' "$src"
./layout
printf '}\n'
