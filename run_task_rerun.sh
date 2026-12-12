#!/bin/bash
# 用法: run_task_rerun.sh TASK  — 手术失败分子后 4 分片并行重跑（新 main_new 含 XR 兜底）
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
TASK=${1:?usage: run_task_rerun.sh TASK}

python3 $BASE/surgery_failed_rerun.py $TASK

run_shard() {
  local s=$1
  for attempt in 1 2 3 4 5 6 7 8; do
    # 每 attempt 前手术本分片（无生成判据），避免 done=true 空转
    python3 $BASE/checkpoint_surgery.py $TASK $s >> $RUN/surgery.log 2>&1
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      export ELLM_CALL_COUNTER=$RUN/calls_task_${TASK}_rerun_shard${s}.jsonl && \
      export PYTHONHASHSEED=0 && \
      ~/miniconda3/envs/ellm_upstream/bin/python main_new.py \
        --task $TASK --rules_dir $RULES \
        --log_file results/task_${TASK}.log \
        --record_file results/task_${TASK}.json \
        --summary_path results/task_${TASK}_summary.csv \
        >> $RUN/task_${TASK}_shard${s}.rerun.log 2>&1 )
    if python3 $BASE/check_done.py $RUN/shard$s/results/task_${TASK}.json.ckpt.json 5 2>/dev/null; then
      echo "shard$s task$TASK RERUN-COMPLETE" >> $RUN/rerun_progress.log
      return 0
    fi
    echo "shard$s task$TASK rerun-attempt$attempt not clean" >> $RUN/rerun_progress.log
  done
  echo "shard$s task$TASK RERUN-FAILED" >> $RUN/rerun_progress.log
}

echo "=== rerun task $TASK start $(date +%H:%M:%S) ===" >> $RUN/rerun_progress.log
pids=""
for s in 1 2 3 4; do
  run_shard $s &
  pids="$pids $!"
done
for p in $pids; do wait $p; done
echo "=== rerun task $TASK done $(date +%H:%M:%S) ===" >> $RUN/rerun_progress.log
