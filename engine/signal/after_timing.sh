#!/usr/bin/env bash
# Use original paired project receipts for a B-only regression replay. No timing data here.
set -euo pipefail
cd "$HOME/lab"
for i in {1..1200}; do
  [[ ! -e pause ]] || exit 1
  if [[ -s results/timing/complete ]]; then
    sleep 2
    python3 -u -B side.py stretch 2922 1 compact &
    secondary=$!
    python3 -u -B run_signal.py confirm 2921 1 compact
    wait "$secondary"
    exit 0
  fi
  if [[ -s final.err ]] && ! kill -0 "$(cat final.pid)" 2>/dev/null; then exit 1; fi
  sleep 2
done
exit 1
