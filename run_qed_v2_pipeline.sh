#!/bin/bash
set -u
BASE=/home/lyw/ellm_mom_20261106
SHARD1=$BASE/ellm_run_shards/shard1
OUT=$BASE/rules_qed_v2_20261108
LOG=$BASE/qed_v2_pipeline.log

{
  cd $SHARD1
  set -a; source $BASE/runtime.env; set +a


  echo "=== step1 生成短板导向规则 $(date +%H:%M:%S) ==="
  ~/miniconda3/envs/ellm_upstream/bin/python generate_qed_rules_v2.py --output $OUT 2>&1 | tail -3

  echo "=== step2 方向性验证 $(date +%H:%M:%S) ==="
  ~/miniconda3/envs/ellm_upstream/bin/python verify_qed_rules.py \
    --rules $OUT/qed.json \
    --molecules $BASE/task103_input_mols.json \
    --output $OUT/qed_verified.json 2>&1 | tail -10

  echo "=== step3 合并进规则库+同步4分片 $(date +%H:%M:%S) ==="
  ~/miniconda3/envs/ellm_upstream/bin/python merge_qed_rules.py $OUT/qed_verified.json

  echo "=== step4 重置 103 ckpt（全量重跑，保证与旧规则数据不混杂） $(date +%H:%M:%S) ==="
  python3 - <<'EOF'
import json
from pathlib import Path
for s in (1, 2, 3, 4):
    p = Path(f"/home/lyw/ellm_mom_20261106/ellm_run_shards/shard{s}/results/task_103.json.ckpt.json")
    d = json.loads(p.read_text(encoding="utf-8"))
    d["completed_inputs"] = []
    d["completed_count"] = 0
    d["done"] = False
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
print("103 ckpt reset for full rerun")
EOF

  echo "=== step5 全量重跑 103 $(date +%H:%M:%S) ==="
  bash $BASE/run_repair_one.sh 103

  echo "=== PIPELINE DONE $(date +%H:%M:%S) ==="
} >> $LOG 2>&1
