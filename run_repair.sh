#!/bin/bash
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
TASKS='101 102 103 104'

run_shard() {
  local task=$1 s=$2
  for attempt in 1 2 3 4 5 6 7 8; do
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      export ELLM_CALL_COUNTER=$RUN/calls_repair_task_${task}_shard${s}.jsonl && \
      export PYTHONHASHSEED=0 && \
      ~/miniconda3/envs/ellm_upstream/bin/python main_new.py \
        --task $task --rules_dir $RULES \
        --log_file results/task_${task}.log \
        --record_file results/task_${task}.json \
        --summary_path results/task_${task}_summary.csv \
        >> $RUN/repair_task_${task}_shard${s}.run.log 2>&1 )
    if python3 $BASE/check_done.py $RUN/shard$s/results/task_${task}.json.ckpt.json 2>/dev/null; then
      echo "shard$s task$task REPAIR-COMPLETE" >> $RUN/repair_progress.log
      return 0
    fi
    echo "shard$s task$task repair-attempt$attempt: not clean" >> $RUN/repair_progress.log
  done
  echo "shard$s task$task REPAIR-FAILED after 8 attempts" >> $RUN/repair_progress.log
}

for task in $TASKS; do
  echo "=== repair task $task start $(date +%H:%M:%S) ===" >> $RUN/repair_progress.log
  pids=""
  for s in 1 2 3 4; do
    run_shard $task $s &
    pids="$pids $!"
  done
  for p in $pids; do wait $p; done
  echo "=== repair task $task done $(date +%H:%M:%S) ===" >> $RUN/repair_progress.log
done
echo "REPAIR_ALL_DONE $(date +%H:%M:%S)" >> $RUN/repair_progress.log
