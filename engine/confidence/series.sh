#!/usr/bin/env bash
set -euo pipefail
cd "$HOME"
for name in kfast ksimple kauto; do
    if ! test -s "lab/patches/$name.patch"; then bash lab/conf/fast.sh "$name"; fi
done
python3 lab/driver.py kchecks 612511 1 15633 kfast ksimple kauto
python3 lab/driver.py ksparse 371496 3 15633 native kfast
bash lab/conf/makewire.sh
python3 lab/driver.py kwarm 16337 1 15633 native kauto
python3 lab/driver.py kheld 5715037 4 15633 native khint kproof kfast ksimple
python3 lab/driver.py kmixed 261398 6 15633 native kproof kfast ksimple
python3 lab/driver.py kwire 442420 6 15633 native kfast kauto
