#!/usr/bin/env bash
# The v2 parser also validates the optional OBS plan. Start only after the previous cycle.
set -euo pipefail
cd "$HOME/lab"
for i in {1..600}; do
  [[ ! -e pause ]] || exit 1
  if [[ -f bridge-verdict.json ]]; then
    sleep 2
    if [[ -f trial-next.py ]]; then
      cp trial-next.py trial.py
    fi
    python3 -u -B batch.py prior7 --folder prior7 --builds project seen --reps 1
    python3 -u -B batch.py prior8 --folder prior8 --builds project seen --reps 1
    exit 0
  fi
  if [[ -s cycle.err ]] && ! kill -0 "$(cat cycle.pid)" 2>/dev/null; then
    echo "Research stage failed, waiting for review" >&2
    exit 1
  fi
  sleep 2
done
exit 1
