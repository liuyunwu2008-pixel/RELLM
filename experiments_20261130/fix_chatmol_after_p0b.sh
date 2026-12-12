#!/bin/bash
# Wait for P0b completion, then restart ChatMol service with correct checkpoint
# dir (GPU). Log everything to fix_chatmol.log.
BASE=/home/lyw/ellm_mom_20261106
LOG=$BASE/fix_chatmol.log
echo "=== fix_chatmol start $(date) ===" >> $LOG

while ! grep -q "P0b conditional-fallback done" $BASE/ellm_run_shards/p0b_progress.log 2>/dev/null; do
  sleep 30
done
echo "P0b done detected $(date)" >> $LOG

# stop old (broken) service: PID list via pgrep, exclude self
for pid in $(pgrep -f 'app_original.py' | grep -v $$); do
  kill $pid 2>/dev/null
  echo "killed old chatmol pid $pid" >> $LOG
done
sleep 3

cd $BASE/chatmol_service
export CHATMOL_ORIGINAL_DIR=$BASE/chatmol_original
setsid nohup ~/miniconda3/envs/ellm_chatmol/bin/python app_original.py \
  >> original_service_8001.log 2>&1 < /dev/null &
echo "new service launched $(date) with CHATMOL_ORIGINAL_DIR=$CHATMOL_ORIGINAL_DIR" >> $LOG

# wait for model load then verify with a real generate request
sleep 90
echo "=== verify $(date) ===" >> $LOG
curl -s -m 5 http://localhost:8001/health >> $LOG 2>&1
echo >> $LOG
curl -s -m 120 -X POST http://localhost:8001/run -H 'Content-Type: application/json' \
  -d '{"task":"generate","input":"Modify CC(=O)Oc1ccccc1C(=O)O to increase logP. It looks like CC(=O)Oc1ccccc1C(=O)O."}' >> $LOG 2>&1
echo >> $LOG
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader >> $LOG 2>&1
echo "=== fix_chatmol done $(date) ===" >> $LOG
