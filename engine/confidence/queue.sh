#!/usr/bin/env bash
# Execute strictly sequentially on an isolated guest. Stop at the first error.
set -euo pipefail
cd "$HOME"
test -e kext.ok
test -e lab/results/ktrain/complete
test -e lab/results/klife/complete
for stage in kvalid kstress kold kaudit; do
    case "$stage" in
        kvalid) args=(452991 4 15633 native khint kstock kgate kguard);;
        kstress) args=(51273 3 15633 native khint kgate kguard);;
        kold) args=(97311 1 15633 native kgate);;
        kaudit) args=(555 1 15633 kgate);;
    esac
    python3 lab/driver.py "$stage" "${args[@]}"
done
