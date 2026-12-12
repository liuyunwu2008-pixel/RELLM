#!/bin/bash
set -uo pipefail
BASE=/home/lyw/ellm_mom_20261106
SHARD1=$BASE/ellm_run_shards/shard1
OUT=$BASE/rules_v2_20261108
LOG=$BASE/rules_v2_pipeline.log
PROPS='logp tpsa NumHAcceptors NumHDonors'
PY=~/miniconda3/envs/ellm_upstream/bin/python

cd $SHARD1
set -a; source $BASE/runtime.env; set +a


# 阶段1：串行生成（并发生成会导致中转站返回非 JSON 输出）
for prop in $PROPS; do
  {
    echo "=== [$prop] 生成 $(date +%H:%M:%S) ==="
    ok=0
    for attempt in 1 2 3 4 5; do
      if $PY generate_rules_v2.py --property $prop --output $OUT > /tmp/gen_${prop}.out 2>&1; then
        ok=1
        break
      fi
      echo "[$prop] 生成第 $attempt 次失败，60s 后重试"
      tail -3 /tmp/gen_${prop}.out
      sleep 60
    done
    if [ "$ok" != "1" ]; then
      echo "[$prop] 生成 3 次全失败，跳过"
      exit 1
    fi
    tail -2 /tmp/gen_${prop}.out
  } >> $LOG.${prop} 2>&1
done

# 阶段2：并行验证+合并
run_verify_merge() {
  local prop=$1
  {
    echo "=== [$prop] 验证 $(date +%H:%M:%S) ==="
    $PY verify_rules_v2.py --property $prop \
      --rules $OUT/$prop.json \
      --molecules $BASE/task103_input_mols.json \
      --output $OUT/${prop}_verified.json 2>&1 | tail -8
    echo "=== [$prop] 合并 $(date +%H:%M:%S) ==="
    $PY merge_rules_v2.py $prop $OUT/${prop}_verified.json
    echo "=== [$prop] 完成 $(date +%H:%M:%S) ==="
  } >> $LOG.${prop} 2>&1
}

for p in $PROPS; do
  run_verify_merge $p &
done
wait
echo "ALL_PROPS_DONE $(date +%H:%M:%S)" >> $LOG
