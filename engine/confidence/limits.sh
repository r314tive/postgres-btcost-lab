#!/usr/bin/env bash
set -euo pipefail
cd "$HOME"
bash lab/conf/limitbuild.sh
python3 lab/driver.py klimitchecks 423561 1 15633 native kbound kcache ksmall kline
python3 lab/driver.py kcapreplay 772981 4 15633 native kbound
python3 lab/driver.py klimit 3486901 4 15633 native kauto kbound
python3 lab/driver.py kmany 581290 4 15633 native kbound kcache
python3 lab/driver.py kfrontier 42157 4 15633 native kcache ksmall kline
python3 lab/driver.py kwirelimit 245492 4 15633 native kcache
python3 lab/driver.py kwireedge 263817 4 15633 native kcache ksmall kline
