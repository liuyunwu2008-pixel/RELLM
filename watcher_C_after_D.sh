#!/bin/bash
# Wait for the D_rep2 launcher to finish (=== D_rep2 done === marker in its progress
# log), then automatically launch the C-rep2 fill. Aborts without launching if a
# balance stop marker is present. Run: setsid nohup ./watcher_C_after_D.sh & (from BASE)
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
WLOG=$RUN/C_after_D_watch.log

echo "=== watcher started $(date) ===" >> $WLOG
while true; do
  if [ -f $RUN/BALANCE_STOPPED ]; then
    echo "$(date) BALANCE_STOPPED present; C rep2 fill NOT launched" >> $WLOG
    exit 1
  fi
  if grep -q '=== D_rep2 done' $RUN/D_rep2_progress.log 2>/dev/null; then
    echo "$(date) D_rep2 finished; launching C rep2 fill" >> $WLOG
    cd $BASE && setsid nohup ./launcher_C_rep2_fill.sh >> $WLOG 2>&1 < /dev/null &
    exit 0
  fi
  sleep 300
done
