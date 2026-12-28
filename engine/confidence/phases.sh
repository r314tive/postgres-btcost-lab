#!/usr/bin/env bash
set -euo pipefail
cd "$HOME"
bash lab/conf/makephase.sh
python3 lab/driver.py kphase 941315 4 15633 native kauto
