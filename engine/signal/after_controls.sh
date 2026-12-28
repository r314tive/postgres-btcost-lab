#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab"
for i in {1..1200}; do
  [[ ! -e pause ]] || exit 1
  if [[ -s results/controls/complete ]]; then
    sleep 2
    python3 -B - <<'PY'
import json
from pathlib import Path
from trial import VAR,sha,require
f=json.loads(Path("freeze.json").read_bytes())
for k,v in f["binaries"].items():
    require(sha((VAR/k/"bin/postgres").read_bytes())==v,k)
for k,v in f["sql"].items():
    require(sha((Path("hold")/k).read_bytes())==v,k)
PY
    exec python3 -u -B run_signal.py hold 2915 1 project trace pulse guard
  fi
  if [[ -s controls.err ]] && ! kill -0 "$(cat controls.pid)" 2>/dev/null; then exit 1; fi
  sleep 2
done
exit 1
