#!/usr/bin/env bash
set -euo pipefail
cd "$HOME"
bash lab/conf/poolbuild.sh
bash lab/conf/makeperf.sh
python3 lab/driver.py kpoolcheck 838521 1 15633 kpool kplus
python3 lab/driver.py kplusassert 341556 1 15633 kplusassert
python3 lab/driver.py kpoolerror 582266 1 15633 native kpool kplus kplusassert
python3 lab/driver.py kperftest 343023 1 15633 kplusassert
python3 lab/driver.py kmechanism 1712233 4 15633 native kcache kpool kplus
python3 lab/driver.py kperf 458126 4 15633 native kcache kpool kplus
make -s -j3 -C "$HOME/checklimit/src/src/test/regress" check >"$HOME/checklimit/plus.tap" 2>&1
tail -6 "$HOME/checklimit/plus.tap"
