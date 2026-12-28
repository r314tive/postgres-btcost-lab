#!/usr/bin/env bash
# Launch the new-parameter study once both controls have finished.
set -euo pipefail
cd "$HOME/lab"
for i in {1..1200}; do
  [[ ! -e pause ]] || exit 1
  if [[ -f results/prior8/complete && -f results/prior7/complete ]]; then
    sleep 2
    exec python3 -u -B holdout.py
  fi
  if [[ -s follow.err ]] && ! kill -0 "$(cat follow.pid)" 2>/dev/null; then
    echo "Missing prior results, inspect follow.err" >&2
    exit 1
  fi
  sleep 2
done
exit 1
