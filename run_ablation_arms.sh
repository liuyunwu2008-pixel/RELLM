#!/bin/bash
# 2x2 消融臂 + 重复实验启动器（v2 修复版）
# 修复：① env_extra 用 `env` 前缀展开（原版裸展开导致 command not found、主程序从未启动）
#       ② surgery 命名已对齐 main_new（task_TAG_MODE.json）
# 臂A: --fix_mol 0 + 无兜底 = 原框架行为（first-candidate acceptance，同后端基线）
# 臂B: 全评估 + 无兜底 = 仅 full-candidate evaluation 修复
# 臂C: --fix_mol 0 + 兜底   = 仅 XR 兜底（XR 仅当为唯一候选时可命中）
# rep1: 102 独立重复（续跑未完成分片）
set -u
BASE=/home/lyw/ellm_mom_20261106
RUN=$BASE/ellm_run_shards
RULES=$BASE/upstream/ELLM-MOM/rules_regenerated_20261106
PROG=$RUN/arms_progress.log

run_one() {
  local task=$1 s=$2 tag=$3 env_extra=$4 extra_args=$5
  for attempt in 1 2 3 4 5 6 7 8; do
    python3 $BASE/checkpoint_surgery.py $task $s $tag >> $RUN/surgery_arms.log 2>&1
    ( cd $RUN/shard$s && set -a && source $BASE/runtime.env && set +a && \
      export ELLM_CALL_COUNTER=$RUN/calls_arm_${tag}_shard${s}.jsonl && \
      export PYTHONHASHSEED=0 && \
      env $env_extra \
      ~/miniconda3/envs/ellm_upstream/bin/python main_new.py \
        --task $task --rules_dir $RULES $extra_args \
        --log_file results/task_${task}_${tag}.log \
        --record_file results/task_${task}_${tag}.json \
        --summary_path results/task_${task}_${tag}_summary.csv \
        >> $RUN/task_${task}_${tag}_shard${s}.run.log 2>&1 )
    if python3 $BASE/check_done.py $RUN/shard$s/results/task_${task}_${tag}.json.ckpt.json 5 >> $RUN/arms_progress.log 2>&1; then
      echo "shard$s task$task $tag COMPLETE" >> $PROG
      return 0
    fi
    echo "shard$s task$task $tag attempt$attempt not clean" >> $PROG
  done
  echo "shard$s task$task $tag FAILED" >> $PROG
}

# ============ 臂A: 原框架行为（first-candidate + 无兜底）============
for t in 202 203; do
  for s in 1 2 3 4; do
    run_one $t $s "armA" "ELLM_XR_FALLBACK=0" "--fix_mol 0" &
  done
done
wait
echo "=== armA done $(date +%H:%M:%S) ===" >> $PROG

# ============ 臂B: 全评估 + 无兜底（noxr）============
for t in 202 203; do
  for s in 1 2 3 4; do
    run_one $t $s "noxr" "ELLM_XR_FALLBACK=0" "" &
  done
done
wait
echo "=== noxr done $(date +%H:%M:%S) ===" >> $PROG

# ============ 臂C: first-candidate + 兜底 ============
for t in 202 203; do
  for s in 1 2 3 4; do
    run_one $t $s "armC" "" "--fix_mol 0" &
  done
done
wait
echo "=== armC done $(date +%H:%M:%S) ===" >> $PROG

# ============ rep1: 102 独立重复 ============
for t in 102; do
  for s in 1 2 3 4; do
    run_one $t $s "rep1" "" "" &
  done
done
wait
echo "=== rep1 done $(date +%H:%M:%S) ===" >> $PROG
echo "=== ALL ARMS DONE $(date +%H:%M:%S) ===" >> $PROG

# 完成后自动收集统计 + 备份（watch_arms_done.sh 也会触发，此处为进程内兜底）
( cd $RUN/shard1 && ~/miniconda3/envs/ellm_upstream/bin/python $BASE/collect_arms_results.py \
  >> $BASE/watch_arms.log 2>&1 ) || true
