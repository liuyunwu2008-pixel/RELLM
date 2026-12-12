#!/bin/bash
# 补全 w/o repairs 列：12 任务的臂 A 消融（--fix_mol 0 + 无兜底 = 原框架行为）
# 202/203 已完成（run_ablation_arms.sh），此处补 101-108、201、204、205、206
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
PROG=$RUN/armA_ext_progress.log

run_one() {
  local task=$1 s=$2
  local tag="armA"
  for attempt in 1 2 3 4 5 6 7 8; do
    python3 $BASE/checkpoint_surgery.py $task $s $tag >> $RUN/surgery_armA_ext.log 2>&1
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      export ELLM_CALL_COUNTER=$RUN/calls_arm_${tag}_shard${s}.jsonl && \
      export PYTHONHASHSEED=0 && \
      env ELLM_XR_FALLBACK=0 \
      ~/miniconda3/envs/ellm_upstream/bin/python main_new.py \
        --task $task --rules_dir $RULES --fix_mol 0 \
        --log_file results/task_${task}_${tag}.log \
        --record_file results/task_${task}_${tag}.json \
        --summary_path results/task_${task}_${tag}_summary.csv \
        >> $RUN/task_${task}_${tag}_shard${s}.run.log 2>&1 )
    if python3 $BASE/check_done.py $RUN/shard$s/results/task_${task}_${tag}.json.ckpt.json 5 >> $PROG 2>&1; then
      echo "shard$s task$task $tag COMPLETE" >> $PROG
      return 0
    fi
    echo "shard$s task$task $tag attempt$attempt not clean" >> $PROG
  done
  echo "shard$s task$task $tag FAILED" >> $PROG
}

# 分批：每批 4 任务 × 4 分片 = 16 进程并行
for batch in "101 102 103 104" "105 106 107 108" "201 204 205 206"; do
  for t in $batch; do
    for s in 1 2 3 4; do
      run_one $t $s &
    done
  done
  wait
  echo "=== batch $batch done $(date +%H:%M:%S) ===" >> $PROG
done
echo "=== ALL ARMA EXT DONE $(date +%H:%M:%S) ===" >> $PROG
