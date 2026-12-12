#!/bin/bash
# 压缩 224 个 run log（40.5GB）释放磁盘，gzip 安全可逆
cd /home/lyw/ellm_mom_20261106/ellm_run_shards || exit 1
ls task_*.run.log 2>/dev/null | xargs -P 6 -I{} gzip -9 "{}"
echo "=== GZIP ALL DONE $(date) ==="
df -h / | tail -1
