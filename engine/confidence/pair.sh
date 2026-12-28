#!/usr/bin/env bash
set -euo pipefail
cd "$HOME"
python3 lab/driver.py kpair 614123 6 15633 native kgate kguard klease kproof
python3 lab/driver.py kpages 6118 1 15633 kproof kgate
if ! test -f lab/patches/kloose.patch; then bash lab/conf/loose.sh kloose; fi
python3 lab/driver.py ksweep 202612 3 15633 native kpilot kloose kgate
python3 lab/driver.py kverify 7278 1 15633 native kproof
python3 lab/driver.py kcross 895406 4 15633 native khint kguard kproof
python3 lab/driver.py kstream 251683 4 15633 native khint kguard kproof
