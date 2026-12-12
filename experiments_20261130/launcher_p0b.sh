#!/bin/bash
# P0b fallback-mode isolation (2026-11-30): tasks 103/105, loose+strict,
# CONDITIONAL fallback (XR enters pool only when edit candidates empty) +
# post-fix executor + convention A. Isolates the fallback-mode variable from P0
# (full fallback). Same main_new.py, ELLM_XR_FALLBACK_MODE=cond.
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
PROG=$RUN/p0b_progress.log

run_one() {
  local task=$1 s=$2 tag=$3
  for attempt in 1 2 3 4 5 6 7 8; do
    python3 $BASE/checkpoint_surgery.py $task $s $tag >> $RUN/surgery_p0b.log 2>&1
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      # ELLM_API_KEY is provided by the runtime environment (not committed)
      export ELLM_XR_FALLBACK_MODE=cond && \
      export ELLM_CALL_COUNTER=$RUN/calls_p0b_${tag}_shard${s}.jsonl && \
      export PYTHONHASHSEED=0 && \
      ~/miniconda3/envs/ellm_upstream/bin/python main_new.py \
        --task $task --rules_dir $RULES \
        --log_file results/task_${task}_${tag}.log \
        --record_file results/task_${task}_${tag}.json \
        --summary_path results/task_${task}_${tag}_summary.csv \
        >> $RUN/task_${task}_${tag}_shard${s}.run.log 2>&1 )
    rc=$?
    if [ $rc -eq 2 ]; then
      echo "shard$s task$task $tag BALANCE_QUOTA_STOP $(date +%H:%M)" >> $PROG
      touch $RUN/BALANCE_STOPPED
      return 2
    fi
    if python3 $BASE/check_done.py $RUN/shard$s/results/task_${task}_${tag}.json.ckpt.json 5 >> $PROG 2>&1; then
      echo "shard$s task$task $tag COMPLETE $(date +%H:%M)" >> $PROG
      return 0
    fi
    echo "shard$s task$task $tag attempt$attempt not clean" >> $PROG
  done
  echo "shard$s task$task $tag FAILED" >> $PROG
}

echo "=== P0b conditional-fallback launch $(date) ===" >> $PROG
for t in 103 105; do for s in 1 2 3 4; do
  run_one $t $s "p0b" &
done; done
wait
echo "=== P0b conditional-fallback done $(date +%H:%M:%S) ===" >> $PROG
