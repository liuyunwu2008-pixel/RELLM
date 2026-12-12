#!/bin/bash
# P2 beam-width validation (2026-11-30): tasks 103/105, beam 1 (control) and
# beam 4 (multi-branch continuation), loose+strict, full fallback, convention A,
# post-fix executor. Same pipeline code for both arms (main_new_beam.py).
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
PROG=$RUN/p2beam_progress.log

run_one() {
  local task=$1 s=$2 beam=$3
  local tag="beam${beam}"
  for attempt in 1 2 3 4 5 6 7 8; do
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      # ELLM_API_KEY is provided by the runtime environment (not committed)
      export ELLM_CALL_COUNTER=$RUN/calls_p2_${tag}_shard${s}.jsonl && \
      export PYTHONHASHSEED=0 && \
      ~/miniconda3/envs/ellm_upstream/bin/python main_new_beam.py \
        --task $task --rules_dir $RULES --beam $beam \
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

echo "=== P2 beam launch $(date) ===" >> $PROG
for t in 103 105; do for s in 1 2 3 4; do
  run_one $t $s 1 &
  run_one $t $s 4 &
done; done
wait
echo "=== P2 beam done $(date +%H:%M:%S) ===" >> $PROG
