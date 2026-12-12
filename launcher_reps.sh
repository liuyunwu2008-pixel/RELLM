#!/bin/bash
# Reviewer-requested repeat runs (2026-12-01): two independent repetitions of
# the six load-bearing cells: 103 strict p0fix/p0b, 105 strict p0fix/p0b,
# 204 strict p204full/p4b. Batch = 4 concurrent shard processes per run;
# two reps of one cell run together (8 processes). ChatMol healthy throughout.
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
PROG=$RUN/reps_progress.log

run_one() {
  local task=$1 s=$2 tag=$3 mode=$4
  for attempt in 1 2 3 4 5 6 7 8; do
    python3 $BASE/checkpoint_surgery.py $task $s $tag >> $RUN/surgery_reps.log 2>&1
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      # ELLM_API_KEY is provided by the runtime environment (not committed)
      export ELLM_XR_FALLBACK_MODE=$mode && \
      export ELLM_CALL_COUNTER=$RUN/calls_reps_${tag}_shard${s}.jsonl && \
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

echo "=== Reviewer repeat runs launch $(date) ===" >> $PROG

# cell, fallback mode
for entry in "103 p0fix full" "103 p0b cond" "105 p0fix full" "105 p0b cond" "204 p204full full" "204 p4b cond"; do
  set -- $entry
  t=$1; tag=$2; mode=$3
  for r in 1 2; do
    for s in 1 2 3 4; do
      run_one $t $s "${tag}_r${r}" $mode &
    done
  done
  wait
  echo "=== cell $t $tag both reps done $(date +%H:%M) ===" >> $PROG
done

echo "=== All reviewer repeat runs done $(date +%H:%M:%S) ===" >> $PROG
