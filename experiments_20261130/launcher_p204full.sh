#!/bin/bash
# P204 full-fallback matched run (2026-12-01): task 204, loose+strict, FULL
# fallback (reference admitted every round) + post-fix executor + convention A
# + delta selection on + ChatMol healthy. Closes the open matched comparison
# in Section 5.3.1: does the full-fallback combination exceed the retrieval
# baseline on 204 strict (87.5%)?
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
PROG=$RUN/p204full_progress.log

run_one() {
  local task=$1 s=$2 tag=$3
  for attempt in 1 2 3 4 5 6 7 8; do
    python3 $BASE/checkpoint_surgery.py $task $s $tag >> $RUN/surgery_p204full.log 2>&1
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      # ELLM_API_KEY is provided by the runtime environment (not committed)
      export ELLM_XR_FALLBACK_MODE=full && \
      export ELLM_CALL_COUNTER=$RUN/calls_p204full_${tag}_shard${s}.jsonl && \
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

echo "=== P204 full-fallback matched launch $(date) ===" >> $PROG
for s in 1 2 3 4; do
  run_one 204 $s "p204full" &
done
wait
echo "=== P204 full-fallback matched done $(date +%H:%M:%S) ===" >> $PROG
