#!/bin/bash
# 补 noxr（臂 B 仅全评估）单属性任务：101-108
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
PROG=$RUN/noxr_single_progress.log
run_one() {
  local task=$1 s=$2
  for attempt in 1 2 3 4 5 6 7 8; do
    python3 $BASE/checkpoint_surgery.py $task $s noxr >> $RUN/surgery_noxr_single.log 2>&1
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      export ELLM_CALL_COUNTER=$RUN/calls_arm_noxr_shard${s}.jsonl && \
      export PYTHONHASHSEED=0 && \
      env ELLM_XR_FALLBACK=0 \
      ~/miniconda3/envs/ellm_upstream/bin/python main_new.py \
        --task $task --rules_dir $RULES \
        --log_file results/task_${task}_noxr.log \
        --record_file results/task_${task}_noxr.json \
        --summary_path results/task_${task}_noxr_summary.csv \
        >> $RUN/task_${task}_noxr_shard${s}.run.log 2>&1 )
    if python3 $BASE/check_done.py $RUN/shard$s/results/task_${task}_noxr.json.ckpt.json 5 >> $PROG 2>&1; then
      echo "shard$s task$task noxr COMPLETE" >> $PROG
      return 0
    fi
    echo "shard$s task$task noxr attempt$attempt not clean" >> $PROG
  done
  echo "shard$s task$task noxr FAILED" >> $PROG
}
for batch in "101 102 103 104" "105 106 107 108"; do
  for t in $batch; do
    for s in 1 2 3 4; do
      run_one $t $s &
    done
  done
  wait
  echo "=== batch $batch done $(date +%H:%M:%S) ===" >> $PROG
done
echo "=== NOXR SINGLE DONE $(date +%H:%M:%S) ===" >> $PROG
