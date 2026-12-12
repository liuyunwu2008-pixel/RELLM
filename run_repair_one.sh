#!/bin/bash
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
TASKS="$1"

run_shard() {
  local task=$1 s=$2
  for attempt in 1 2 3 4 5 6 7 8; do
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      export ELLM_CALL_COUNTER=$RUN/calls_v2_task_${task}_shard${s}.jsonl && \
      export PYTHONHASHSEED=0 && \
      ~/miniconda3/envs/ellm_upstream/bin/python main_new.py \
        --task $task --rules_dir $RULES \
        --log_file results/task_${task}.log \
        --record_file results/task_${task}.json \
        --summary_path results/task_${task}_summary.csv \
        >> $RUN/v2_task_${task}_shard${s}.run.log 2>&1 )
    if python3 $BASE/check_done.py $RUN/shard$s/results/task_${task}.json.ckpt.json 2>/dev/null; then
      echo "shard$s task$task V2-COMPLETE" >> $RUN/v2_progress.log
      return 0
    fi
    echo "shard$s task$task v2-attempt$attempt: not clean" >> $RUN/v2_progress.log
  done
  echo "shard$s task$task V2-FAILED" >> $RUN/v2_progress.log
}

for task in $TASKS; do
  echo "=== v2 task $task start $(date +%H:%M:%S) ===" >> $RUN/v2_progress.log
  pids=""
  for s in 1 2 3 4; do
    run_shard $task $s &
    pids="$pids $!"
  done
  for p in $pids; do wait $p; done
  echo "=== v2 task $task done $(date +%H:%M:%S) ===" >> $RUN/v2_progress.log
done
echo "V2_ALL_DONE $(date +%H:%M:%S)" >> $RUN/v2_progress.log
