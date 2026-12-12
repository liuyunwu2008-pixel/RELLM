#!/bin/bash
# 监视 arms 实验完成信号，完成后自动收集+统计+备份结果
# 用法: nohup bash watch_arms_done.sh >> ~/ellm_mom_20261106/watch_arms.log 2>&1 &
set -u
BASE=/home/lyw/ellm_mom_20261106
PROG=$BASE/ellm_run_shards/arms_progress.log
LAST_SIG=$(grep -c "ALL ARMS DONE" "$PROG" 2>/dev/null)
LAST_SIG=${LAST_SIG:-0}

while true; do
  CUR_SIG=$(grep -c "ALL ARMS DONE" "$PROG" 2>/dev/null)
  CUR_SIG=${CUR_SIG:-0}
  if [ "$CUR_SIG" -gt "$LAST_SIG" ]; then
    echo "$(date '+%F %T') ALL ARMS DONE detected, collecting..." >> "$BASE/watch_arms.log"
    ( cd "$BASE/ellm_run_shards/shard1" && \
      ~/miniconda3/envs/ellm_upstream/bin/python "$BASE/collect_arms_results.py" \
      >> "$BASE/watch_arms.log" 2>&1 )
    echo "$(date '+%F %T') collection finished, exit" >> "$BASE/watch_arms.log"
    exit 0
  fi
  # 主进程已退出但没有完成信号 → 报告异常并退出（避免无限空转）
  if ! pgrep -f "bash run_ablation_arms.sh" > /dev/null 2>&1; then
    echo "$(date '+%F %T') launcher exited without ALL ARMS DONE (check arms_progress.log), collecting partial results anyway" >> "$BASE/watch_arms.log"
    ( cd "$BASE/ellm_run_shards/shard1" && \
      ~/miniconda3/envs/ellm_upstream/bin/python "$BASE/collect_arms_results.py" \
      >> "$BASE/watch_arms.log" 2>&1 )
    exit 0
  fi
  sleep 120
done
