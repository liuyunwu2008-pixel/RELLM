#!/bin/bash
# P3 structure-gate validation (2026-11-30): tasks 103/105, tau 0 (baseline) and
# tau 0.4 (structure-constrained acceptance), loose+strict, full fallback,
# convention A, post-fix executor. Same pipeline code (main_new_constr.py).
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
PROG=$RUN/p3constr_progress.log

run_one() {
  local task=$1 s=$2 tau=$3
  local tag="tau${tau}"
  for attempt in 1 2 3 4 5 6 7 8; do
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      # ELLM_API_KEY is provided by the runtime environment (not committed)
      export ELLM_CALL_COUNTER=$RUN/calls_p3_${tag}_shard${s}.jsonl && \
      export PYTHONHASHSEED=0 && \
      ~/miniconda3/envs/ellm_upstream/bin/python main_new_constr.py \
        --task $task --rules_dir $RULES --tau $tau \
        --record_file results/task_${task}_${tag}.json \
        --log_file results/task_${task}_${tag}.log \
        >> $RUN/task_${task}_${tag}_shard${s}.run.log 2>&1 )
    rc=$?
    if [ $rc -eq 2 ]; then
      echo "shard$s task$task $tag BALANCE_QUOTA_STOP $(date +%H:%M)" >> $PROG
      touch $RUN/BALANCE_STOPPED
      return 2
    fi
    if [ $rc -eq 0 ]; then
      echo "shard$s task$task $tag DONE $(date +%H:%M)" >> $PROG
      return 0
    fi
    echo "shard$s task$task $tag attempt$attempt rc=$rc" >> $PROG
  done
  echo "shard$s task$task $tag FAILED" >> $PROG
}

echo "=== P3 structure-gate launch $(date) ===" >> $PROG
for t in 103 105; do for s in 1 2 3 4; do
  run_one $t $s 0 &
  run_one $t $s 0.4 &
done; done
wait
echo "=== P3 structure-gate done $(date +%H:%M:%S) ===" >> $PROG
