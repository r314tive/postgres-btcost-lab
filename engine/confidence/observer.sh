#!/usr/bin/env bash
# Post-discovery controls for the effect of reading the table during inspection.
set -euo pipefail
cd "$HOME"
test -f lab/results/kperf/complete
test -f lab/results/kleaves/complete
python3 lab/driver.py kpristine 875142 1 15633 kmap kmapcap
python3 lab/driver.py kobserve 692180 1 15633 kmap
python3 lab/driver.py kheap 354701 1 15633 kmap
