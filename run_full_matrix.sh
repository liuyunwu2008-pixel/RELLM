#!/bin/bash
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
TASKS='101 102 103 104 105 106 107 108 201 202 203 204 205 206'
MAX_BAD=5   # 手术重跑后仍失败的顽固分子上限（每分片 50 分子）

run_shard() {
  local task=$1 s=$2
  for attempt in 1 2 3 4 5 6 7 8; do
    # 每 attempt 前手术本分片：删失败分子并重置 done，避免 done=true 空转
    python3 $BASE/checkpoint_surgery.py $task $s >> $RUN/surgery.log 2>&1
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      export ELLM_CALL_COUNTER=$RUN/calls_task_${task}_shard${s}.jsonl && \
      export PYTHONHASHSEED=0 && \
      ~/miniconda3/envs/ellm_upstream/bin/python main_new.py \
        --task $task --rules_dir $RULES \
        --log_file results/task_${task}.log \
        --record_file results/task_${task}.json \
        --summary_path results/task_${task}_summary.csv \
        >> $RUN/task_${task}_shard${s}.run.log 2>&1 )
    if python3 $BASE/check_done.py $RUN/shard$s/results/task_${task}.json.ckpt.json $MAX_BAD 2>/dev/null; then
      echo "shard$s task$task COMPLETE" >> $RUN/progress.log
      return 0
    fi
    n=$(grep -c 'num_correct' $RUN/task_${task}_shard${s}.run.log 2>/dev/null || true)
    n=${n:-0}
    echo "shard$s task$task attempt$attempt: not done (lines=$n), resume" >> $RUN/progress.log
  done
  echo "shard$s task$task FAILED after 8 attempts" >> $RUN/progress.log
  return 1
}

failed=0
for task in $TASKS; do
  case "$task" in
    101|102) needed='logp';;
    103|104) needed='qed';;
    105|106) needed='tpsa';;
    107) needed='NumHAcceptors';;
    108) needed='NumHDonors';;
    201) needed='logp NumHAcceptors';;
    205|206) needed='logp tpsa';;
    202) needed='logp NumHAcceptors';;
    203|204) needed='logp NumHDonors';;
    *) needed='';;
  esac
  for prop in $needed; do
    for i in $(seq 1 601); do
      [ -f "$RULES/$prop.json" ] && break
      sleep 30
    done
    if [ ! -f "$RULES/$prop.json" ]; then
      echo "FATAL: $prop.json missing for task $task" >> $RUN/progress.log
      exit 1
    fi
  done

  echo "=== task $task start $(date +%H:%M:%S) ===" >> $RUN/progress.log
  pids=""
  for s in 1 2 3 4; do
    run_shard $task $s &
    pids="$pids $!"
  done
  for p in $pids; do
    wait $p || failed=$((failed+1))
  done
  echo "=== task $task done $(date +%H:%M:%S) ===" >> $RUN/progress.log
done
echo "ALL_TASKS_DONE $(date +%H:%M:%S) failed_shards=$failed" >> $RUN/progress.log
[ "$failed" -eq 0 ]
