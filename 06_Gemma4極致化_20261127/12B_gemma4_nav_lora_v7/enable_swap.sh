#!/bin/bash
# 為 12B + MTP 部署啟用 NVMe swapfile（Jetson Orin NX）
# 依據：NVIDIA Jetson AI Lab / jetson-ai-lab.com RAM optimization 指南
#   - ZRAM 對 LLM 是陷阱（仍佔 RAM）→ 使用 NVMe swapfile
#   - swappiness 調低，避免模型權重頁被換出（會嚴重傷延遲）
set -e

echo "=== 1. 停用現有 swapfile ==="
swapoff /swapfile 2>/dev/null || true
echo "   done"

echo "=== 2. 重建 8GB swapfile ==="
rm -f /swapfile
fallocate -l 8G /swapfile
chmod 600 /swapfile
mkswap /swapfile
echo "   done"

echo "=== 3. 啟用 ==="
swapon /swapfile
echo "   done"

echo "=== 4. swappiness = 10（低，保護模型權重）==="
sysctl -w vm.swappiness=10
echo "vm.swappiness=10" > /etc/sysctl.d/99-llm-swap.conf
echo "   done"

echo
echo "=== 驗證 ==="
swapon --show
echo
free -m
echo
echo "fstab 既有設定（應已存在，不需重複加）:"
grep -i swap /etc/fstab || echo "  (無，需要手動加)"
