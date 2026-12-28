#!/usr/bin/env bash
# Execute one queue at a time. The driver resumes an identical schedule.
set -euo pipefail
cd "$HOME"
test -e rules-built
python3 -B lab/driver.py rcheck 181201 1 15633 kfixed klinear
python3 -B lab/driver.py rfirst 181207 2 15633 native kpool kfixed kplus klinear
python3 -B lab/driver.py rsecond 181211 2 15633 native kpool kfixed kplus klinear
python3 -B lab/driver.py rthird 181217 2 15633 native kpool kfixed kplus klinear
python3 -B lab/driver.py rlifea 181219 2 15633 native kpool kfixed kplus klinear
python3 -B lab/driver.py rlifeb 181223 2 15633 native kpool kfixed kplus klinear
