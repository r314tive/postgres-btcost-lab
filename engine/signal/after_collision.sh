#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab"
for i in {1..1200}; do
  [[ ! -e pause ]] || exit 1
  if [[ -s results/collision/complete && -s results/fresh/complete && -s results/repair/complete ]]; then
    sleep 2
    exec python3 -u -B run_signal.py timing 2917 16 project pulse proxy guard seen compact
  fi
  if [[ -s collision.err ]] && ! kill -0 "$(cat collision.pid)" 2>/dev/null; then exit 1; fi
  sleep 2
done
exit 1
