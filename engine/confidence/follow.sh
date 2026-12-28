#!/usr/bin/env bash
set -euo pipefail
cd "$HOME"
for name in memory lease; do
    if ! test -f "lab/patches/k$name.patch"; then
        bash "lab/conf/$name.sh" "k$name"
    fi
done
if ! test -f lab/patches/kproof.patch; then bash lab/conf/proof.sh kproof; fi
python3 lab/driver.py kspot 670 1 15633 kproof native klease
python3 lab/driver.py kchange 19829 1 15633 native kguard kmemory klease
python3 lab/driver.py kfollow 8917 4 15633 native khint kguard kmemory klease
python3 lab/driver.py kcounter 79144 3 15633 native kpilot klease
python3 lab/driver.py ktx 67952 4 15633 native kguard kmemory klease
python3 lab/driver.py kproofset 1911 4 15633 native kguard klease kproof
