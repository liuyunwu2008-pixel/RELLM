#!/bin/bash
# 103 independent test-set rerun (P0-1 leak resolution):
# 200 freshly sampled molecules (excluded from rulebank generation and the
# original test set, Tanimoto<=0.5 vs original inputs), frozen hybrid rule bank,
# full repaired pipeline (XR fallback + full-candidate evaluation), 4 shards.
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
TASK=103
TAG=indep103
MAX_BAD=5   # unresolvable-molecule ceiling per shard

run_shard() {
  local s=$1
  for attempt in 1 2 3 4 5 6 7 8; do
    python3 $BASE/checkpoint_surgery.py $TASK $s $TAG >> $RUN/surgery_indep103.log 2>&1
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      export ELLM_CALL_COUNTER=$RUN/calls_indep103_shard${s}.jsonl && \
      export PYTHONHASHSEED=0 && \
      export ELLM_INPUT_FILE=data/small_molecule/small_molecule_editing_indep103.txt && \
      ~/miniconda3/envs/ellm_upstream/bin/python main_new.py \
        --task $TASK --rules_dir $RULES \
        --log_file results/task_${TASK}_${TAG}.log \
        --record_file results/task_${TASK}_${TAG}.json \
        --summary_path results/task_${TASK}_${TAG}_summary.csv \
        >> $RUN/task_${TASK}_${TAG}_shard${s}.run.log 2>&1 )
    rc=$?
    if [ $rc -eq 2 ]; then
      # 余额/配额不足：进度已保存，停止本分片全部 attempt，等待充值后重新运行本脚本续跑
      echo "shard$s BALANCE_STOPPED $(date +%H:%M:%S) (exit 2, progress saved)" >> $RUN/indep103_progress.log
      touch $RUN/shard$s/results/task_${TASK}_${TAG}_BALANCE_STOPPED
      return 2
    fi
    if python3 $BASE/check_done.py $RUN/shard$s/results/task_${TASK}_${TAG}.json.ckpt.json $MAX_BAD 2>/dev/null; then
      echo "shard$s COMPLETE $(date +%H:%M:%S)" >> $RUN/indep103_progress.log
      return 0
    fi
    echo "shard$s attempt$attempt not clean $(date +%H:%M:%S)" >> $RUN/indep103_progress.log
  done
  echo "shard$s FAILED $(date +%H:%M:%S)" >> $RUN/indep103_progress.log
  return 1
}

failed=0
pids=""
for s in 1 2 3 4; do
  run_shard $s &
  pids="$pids $!"
done
for p in $pids; do
  wait $p || failed=$((failed+1))
done
echo "INDEP103_ALL_DONE $(date +%H:%M:%S) failed_shards=$failed" >> $RUN/indep103_progress.log
[ "$failed" -eq 0 ]
