#!/bin/bash
RULES=/home/lyw/ellm_mom_20261106/upstream/ELLM-MOM/rules_regenerated_20261106
TEST=/home/lyw/ellm_mom_20261106/upstream/ELLM-MOM/data/small_molecule/small_molecule_editing.txt
for i in $(seq 1 150); do
  n=$(ls $RULES/*.json 2>/dev/null | grep -v rejected | wc -l)
  if [ "$n" -ge 5 ]; then break; fi
  if ! pgrep -f 'generate_rule_resources' > /dev/null 2>&1; then
    echo "RULE_GEN_DIED with $n/5 rules"; exit 1
  fi
  sleep 60
done
echo "RULES_READY n=$n at $(date)"
head -3 $TEST.bak > $TEST
echo "pilot molecules:"; cat $TEST
cd /home/lyw/ellm_mom_20261106/upstream/ELLM-MOM
set -a; source /home/lyw/ellm_mom_20261106/runtime.env; set +a

echo "PILOT_LAUNCHED pid=$!"
