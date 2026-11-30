#!/usr/bin/env bash
# 12B nav-LoRA v7 + MTP 正式啟動腳本（可重現）
#
# 與 11/29 版本的差異：
#   1. 移除 --chat-template-kwargs {"enable_thinking":false}
#      → 它與 --reasoning off 並存時 llama.cpp 會警告 deprecated，
#        且實測會讓 <|channel>thought 思考通道偶爾外洩（吃掉約 5 題 EM）。
#   2. 其餘參數與 mtp_final 相同（n_max=5 / Q4_0 draft / ubatch 64 / swa-full）。
#
# 用法： bash start-server-mtp.sh [logfile]
set -euo pipefail

LLAMA=/home/jetson/local-llm/build-sm87/bin/llama-server
MODEL=/home/jetson/Desktop/gemma-4-12b-nav-lora-v7-Q4_K_M.gguf
DRAFT=/home/jetson/Desktop/LLM_faster/11_28/實驗12B/mtp/dl/MTP/mtp-gemma-4-12B-it-Q4_0.gguf
LOG=${1:-/home/jetson/Desktop/LLM_faster/11_28/實驗12B/server-gui-mtp3.log}

# 先清掉佔用 8080 的舊 process（用 fuser，避免 pkill -f 誤殺自己的 shell）
fuser -k 8080/tcp 2>/dev/null || true
sleep 2

exec "$LLAMA" \
  -m "$MODEL" \
  -md "$DRAFT" \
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