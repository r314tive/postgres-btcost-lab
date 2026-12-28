#!/usr/bin/env bash
set -euo pipefail
cd "$HOME"
bash lab/conf/makediff.sh
python3 lab/driver.py kdiff 351391 4 15633 native kauto
