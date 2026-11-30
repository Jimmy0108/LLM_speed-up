#!/usr/bin/env bash
# Ornith 1.5 9B v6 (nav-LoRA, 內含 MTP nextn) 啟動腳本
#
# 模型：ornith-9b-v6-Q4_K_M.gguf（5.43 GB，Qwen3.5 架構，394 tensor）
# MTP：內含 blk.32.nextn.*（eh_proj / enorm / hnorm / shared_head_norm）
#      → 不需 -md，--spec-type draft-mtp 直接生效
#
# 用法： bash start-server-9b.sh [logfile]
set -euo pipefail

LLAMA=/home/jetson/local-llm/build-sm87/bin/llama-server
MODEL=/home/jetson/local-llm/models/ornith-9b-v6/ornith-9b-v6-Q4_K_M.gguf
LOG=${1:-/tmp/opencode/server-9b.log}

fuser -k 8080/tcp 2>/dev/null || true
sleep 2

exec "$LLAMA" \
  -m "$MODEL" \
  --spec-type draft-mtp \
  --spec-draft-n-max 5 \
  --spec-draft-n-ubatch 64 \
  -ngl 99 -fa on \
  -c 2048 -b 1024 -ub 256 -t 4 \
  -ctk q8_0 -ctv q8_0 \
  -np 1 --swa-full \
  --reasoning off \
  --host 0.0.0.0 --port 8080 \
  >"$LOG" 2>&1