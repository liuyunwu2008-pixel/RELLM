#!/bin/bash
# Watch P0b completion, then auto-collect results.
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
PROG=$RUN/p0b_progress.log
WLOG=$RUN/p0b_watch.log
echo "watch_p0b start $(date)" >> $WLOG
while true; do
  if grep -q "P0b conditional-fallback done" $PROG 2>/dev/null; then
    echo "done detected $(date)" >> $WLOG
    sleep 10
    python3 $BASE/collect_p0b.py >> $WLOG 2>&1
    echo "collection finished $(date)" >> $WLOG
    exit 0
  fi
  if [ -f $RUN/BALANCE_STOPPED ]; then
    echo "BALANCE_STOPPED $(date)" >> $WLOG
    exit 0
  fi
  sleep 60
done
