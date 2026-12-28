#!/usr/bin/env bash
# Enter the next stage only after the previous writer has sealed the data and exited.
set -euo pipefail
cd "$HOME/lab"
for i in {1..600}; do
  [[ ! -e pause ]] || exit 1
  if [[ -f results/matrix/complete ]]; then
    sleep 2
    exec python3 -u -B cycle.py
  fi
  if [[ -s matrix.err ]] && ! kill -0 "$(cat matrix.pid)" 2>/dev/null; then
    echo "Matrix failed, waiting for review" >&2
    exit 1
  fi
  sleep 2
done
exit 1
