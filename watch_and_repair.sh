#!/bin/bash
# 等 task 104 全部分片完成后自动启动 102/103 修复重跑
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards

while true; do
  all_done=1
  for s in 1 2 3 4; do
    ckpt=$RUN/shard$s/results/task_104.json.ckpt.json
    if [ ! -f "$ckpt" ] || ! python3 -c "import json,sys; d=json.load(open('$ckpt')); sys.exit(0 if d.get('done') else 1)" 2>/dev/null; then
      all_done=0
      break
    fi
  done
  if [ "$all_done" = "1" ]; then
    echo "task104 all shards done at $(date +%H:%M:%S), waiting 5min for matrix attempt loop to exhaust" >> $RUN/repair_progress.log
    sleep 300
    # 手术：清除 101-104 所有失败分子（无生成）的 ckpt 记录
    # checkpoint_surgery.py 接口为单任务 TASK [SHARD]，逐任务调用
    for t in 101 102 103 104; do
      python3 $BASE/checkpoint_surgery.py $t >> $RUN/repair_progress.log 2>&1
    done
    nohup bash $BASE/run_repair.sh >> $RUN/repair_launcher.log 2>&1 &
    exit 0
  fi
  sleep 300
done
