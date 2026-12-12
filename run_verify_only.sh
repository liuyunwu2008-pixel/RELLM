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


run_one() {
  local prop=$1
  {
    echo "=== [$prop] 重验证 $(date +%H:%M:%S) ==="
    $PY verify_rules_v2.py --property $prop       --rules $OUT/$prop.json       --molecules $BASE/task103_input_mols.json       --output $OUT/${prop}_verified.json 2>&1 | tail -4
    echo "=== [$prop] 重新合并 $(date +%H:%M:%S) ==="
    $PY merge_rules_v2.py $prop $OUT/${prop}_verified.json
    echo "=== [$prop] 完成 $(date +%H:%M:%S) ==="
  } >> $LOG.${prop} 2>&1
}

for p in $PROPS; do
  run_one $p &
done
wait
echo "VERIFY_ALL_DONE $(date +%H:%M:%S)" >> $LOG
