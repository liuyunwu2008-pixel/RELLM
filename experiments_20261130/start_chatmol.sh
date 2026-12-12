#!/bin/bash
# Start original ChatMol service with correct checkpoint dir (GPU).
cd ~/ellm_mom_20261106/chatmol_service
export CHATMOL_ORIGINAL_DIR=/home/lyw/ellm_mom_20261106/chatmol_original
setsid nohup ~/miniconda3/envs/ellm_chatmol/bin/python app_original.py \
  >> original_service_8001.log 2>&1 < /dev/null &
echo "ChatMol service launched (CHATMOL_ORIGINAL_DIR=$CHATMOL_ORIGINAL_DIR)"
