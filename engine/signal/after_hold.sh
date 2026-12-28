#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab"
for i in {1..1200}; do
  [[ ! -e pause ]] || exit 1
  if [[ -s results/hold/complete ]]; then
    sleep 2
    exec python3 -u -B run_signal.py collision 2916 1 project trace proxy guard
  fi
  if [[ -s hold.err ]] && ! kill -0 "$(cat hold.pid)" 2>/dev/null; then exit 1; fi
  sleep 2
done
exit 1
