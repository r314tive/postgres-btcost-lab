#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab"
python3 -u -B side.py repair 2919 2 project compact
python3 -u -B side.py fresh 2920 1 project compact
