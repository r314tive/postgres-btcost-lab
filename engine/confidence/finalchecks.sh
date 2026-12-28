#!/usr/bin/env bash
# Sequential follow-ups after the client experiments. No competing build during timing.
set -euo pipefail
cd "$HOME"
test -e lab/results/kwire/complete
bash lab/conf/fastassert.sh
bash lab/conf/limits.sh
bash lab/conf/limitassert.sh
bash lab/conf/leaves.sh
