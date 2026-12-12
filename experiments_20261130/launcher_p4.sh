#!/bin/bash
# P4 edit-only arm (2026-11-30): tasks 103/105, loose+strict,
# post-fix executor + convention A, XR fallback OFF (ELLM_XR_FALLBACK=0).
# Edit-only arm for P4 three-way comparison (retrieval-only / edit-only / full).
# Retrieval-only arm is zero-token (retrieval_only_strict.py); full arm = P0b.
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
PROG=$RUN/p4_progress.log

run_one() {
  local task=$1 s=$2 tag=$3
  for attempt in 1 2 3 4 5 6 7 8; do
    python3 $BASE/checkpoint_surgery.py $task $s $tag >> $RUN/surgery_p4.log 2>&1
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      # ELLM_API_KEY is provided by the runtime environment (not committed)
      export ELLM_XR_FALLBACK=0 && \
      export ELLM_CALL_COUNTER=$RUN/calls_p4_${tag}_shard${s}.jsonl && \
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

echo "=== P4 edit-only launch $(date) ===" >> $PROG
for t in 103 105; do for s in 1 2 3 4; do
  run_one $t $s "p4edit" &
done; done
wait
echo "=== P4 edit-only done $(date +%H:%M:%S) ===" >> $PROG
