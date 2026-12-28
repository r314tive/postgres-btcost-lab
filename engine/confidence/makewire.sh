#!/usr/bin/env bash
set -euo pipefail
pg=$HOME/b8/inst
cd "$HOME/lab/conf"
src=$(sha256sum wire.c | cut -d' ' -f1)
cc -O2 -Wall -Wextra -Werror -std=c99 -I"$pg/include" "-DWIRE_SOURCE=\"$src\"" wire.c -L"$pg/lib" -Wl,-rpath,"$pg/lib" -lpq -o wire
sha256sum wire wire.c
