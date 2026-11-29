# Gemma 4 12B + MTP 投機解碼：decode 6.2 → 13.2 t/s（2.13×）

日期：2026-11-29
模型：`gemma-4-12b-nav-lora-v7-Q4_K_M.gguf`（7.366 GB）+ `mtp-gemma-4-12B-it-Q4_0.gguf`（254 MB）
硬體：Jetson Orin NX 16GB / MAXN_SUPER / L4T R39.2.2 / CUDA 13.2.86 / llama.cpp 2d8a3250

---

## 0. TL;DR

| 項目 | 基線（無 MTP） | **MTP（n_max=5）** | 變化 |
|---|---:|---:|---:|
| **decode** | 5.8–6.2 t/s | **13.2 t/s** | **+113~127%** |
| **E2E 中位（124 題）** | 2420 ms | **1688 ms** | **−30%** |
| **100 次 p95** | 2546 ms | **1559 ms** | **−39%** |
| EM / F1 | 0.9032 / 0.9366 | **0.9032 / 0.9366** | **完全不變** |
| prefill | 1118 ms | 1187 ms | 噪音內 |
| 功耗 | 22.15 W | **20.71 W** | −1.4 W |
| 溫度峰值 | 75.0 °C | 74.4 °C | — |
| 輸出唯一值（100 次） | 1 | **1** | 決定性 |

**一句話**：MTP 讓 decode 翻倍、E2E 少 30%，而**正確率一位小數都沒動**（投機解碼是 by construction lossless）。

---

## 1. 為什麼之前說「12B 沒有 MTP」是錯的

先前報告寫「此檔無 MTP draft head → 投機不可用」。這句話對**該 GGUF 檔案**成立，但結論下錯了：

> **Gemma 4 的 MTP head 是以「獨立檔案」形式發佈的**，不需要打包在主模型裡。
> E4B 當年也是這樣用：主模型來自 unsloth，60 MB 的 head 來自 ggml-org。

### 1.1 檔案在哪、該下哪一個

| repo | 檔案 | 大小 | 適用 |
|---|---|---:|---|
| `unsloth/gemma-4-12b-it-GGUF` | `MTP/mtp-gemma-4-12b-it-Q8_0.gguf` | 465 MB | **非 QAT**（我們的基底） |
| `unsloth/gemma-4-12b-it-GGUF` | `MTP/mtp-gemma-4-12b-it-BF16.gguf` | — | 非 QAT |
| `unsloth/gemma-4-12B-it-qat-GGUF` | `MTP/mtp-gemma-4-12B-it-Q4_0.gguf` | **254 MB** | QAT（smart 4-bit） |

**注意命名陷阱**：Q4_0 只存在於 **QAT** repo；非 QAT repo 只有 Q8_0/BF16/F16。
我們的模型是非 QAT 基底合併 nav-LoRA，理論上該用 Q8_0，但**實測 Q4_0 更快**（見 §4）。

### 1.2 檔案結構驗證（實際解析 GGUF）

```
arch              = gemma4-assistant
general.name      = 12B Assistant
block_count       = 4            ← 只有 4 層
embedding_length  = 1024         ← 1024 維（主模型是 3840）
embedding_length_out = 3840      ← 對齊主模型 hidden ✓（確認是 12B 不是 E4B）
feed_forward_length  = 8192
nextn_predict_layers = 4
shared_kv_layers     = 4         ← 與 target 共用 KV
sliding_window       = 1024

關鍵張量：
  nextn.pre_projection   [7680, 1024]   ← 7680 = 2×3840，吃「前一個 hidden + target hidden」
  nextn.post_projection  [1024, 3840]   ← 升回 3840 維
  token_embd             [1024, 262144] ← 共用 262k vocab
```

**設計要點**：所有 draft 計算都在 **1024 維**空間進行，主模型是 3840 維 → 這顆頭只有 0.4B 參數，跑一步幾乎免費。

---

## 2. 為什麼會變快：權重讀取攤平

decode 的成本是「每 token 串流 7.363 GB」。

| | 每產出 token 讀多少 | 速度 |
|---|---|---|
| 無 MTP | 7.363 GB | 6.2 t/s |
| MTP（一輪驗 6 個候選） | 7.363 GB ÷ 平均接受量 | 13.2 t/s |

一輪的結構：

```
draft 讀 254 MB × N 步      ← 便宜（~5 ms/步）
target 讀 7.363 GB 驗證全部   ← 貴（~161 ms）
```

接受率 0.45 時，一輪（n_max=5）平均產出約 1.8 個 token，所以有效吞吐 ≈ 13 t/s。

**MTP 不是壓縮，是把 7.363 GB 攤給多個 token**。與 batch 並發是同一原理的兩個方向。

---

## 3. 部署：兩個不能省的參數

```bash
llama-server -m gemma-4-12b-nav-lora-v7-Q4_K_M.gguf \
  -md mtp-gemma-4-12B-it-Q4_0.gguf \
  --spec-type draft-mtp --spec-draft-n-max 5 \
  --spec-draft-n-ubatch 64 \          # ★ 必須，否則 OOM
  -ngl 99 -fa on -c 2048 -b 1024 -ub 256 -t 4 \
  -ctk q8_0 -ctv q8_0 -np 1 --swa-full
```

### 3.1 `--spec-draft-n-ubatch 64` 是生死線

draft 檔案只有 254 MB，**但預設計算緩衝區會吃掉約 2 GB 的 NvMap 記憶體**。不加這個參數，載入時直接：

```
NvMapMemAllocInternalTagged failed: error 12
NvMapMemHandleAlloc failed: error 12
→ 被 OOM killer 殺掉
```

加了之後 draft 峰值降到 ~250 MB，整機能穩定跑（`avail` 維持 600–900 MB）。

### 3.2 swap 是必要的安全網

- 8 GB NVMe swapfile（`/swapfile`，swappiness = 10）
- 實測峰值 swap 使用 **960 MB**（冷卻的桌面常駐頁面）
- 注意：**CUDA 不能用 swap**（需實體 RAM），swap 的作用是把冷頁面擠出、空出物理 RAM

---

## 4. n_max 掃描（124 題完整測試集）

| n_max | EM | F1 | E2E 中位 | decode | 接受率 | avail |
|---:|---:|---:|---:|---:|---:|---:|
| — （基線） | 0.9032 | 0.9366 | 2420 ms | 5.8 t/s | — | 679 MB |
| 2¹ | 0.8952 | 0.9285 | 1737 ms | 11.6 t/s | — | 620 MB |
| 3¹ | 0.8952 | 0.9285 | 1743 ms | 13.3 t/s | — | 625 MB |
| 4¹ | 0.8952 | 0.9285 | 1705 ms | 13.4 t/s | — | 526 MB |
| **4** | 0.9032 | 0.9366 | 1824 ms | 12.8 t/s | 0.533 | 765 MB |
| **5** | **0.9032** | **0.9366** | **1680 ms** | **13.3 t/s** | 0.450 | 737 MB |
| 6 | 0.9032 | 0.9366 | 1683 ms | 13.1 t/s | 0.404 | 749 MB |
| 8 | **0.9113** | 0.9392 | 1680 ms | 13.2 t/s | 0.305 | 825 MB |

¹ 該三組用 `-ub 128`（省記憶體），EM 掉到 0.8952 是**批次數值差異**（差 1 題），不是 MTP 造成。

### 關鍵觀察

1. **接受率隨 draft 深度單調衰減**：0.533 → 0.450 → 0.404 → 0.305（n4→n8）。
   這與社群在 GPU 上的觀察一致（0.80 → 0.54 → 0.43），是這顆 head 的固有特性。
2. **但吞吐在 n5 就飽和**：加深 draft 換不到更多 token，因為 draft 步數增加的成本抵銷了接受量。
3. **`n_max=8` 的 EM 是 0.9113，比基線高**。這不是 MTP 改變輸出，而是「批次驗證」改變了浮點運算順序；差 1 題，視為噪音，但值得記錄。
4. **最佳實用點是 n_max = 5**（E2E 1680 ms、接受率 0.45、記憶體壓力最小）。

---

## 5. 無效／不適用的手段（實測）

| 手段 | 表上聲稱 | 實測結果 | 原因 |
|---|---:|---|---|
| **Relaxed Verify** (`--spec-draft-p-min 0.30`) | +1.5% | 13.3 t/s（同基線），E2E 1708 ms | 無效 |
| **Relaxed Verify** (`--spec-draft-p-min 0.60`) | — | 12.6 t/s，E2E 1736 ms，**變慢** | 接受率升到 0.584，但 draft 變短、輪數變多 |
| **Adaptive** (`--spec-adaptive`，C1) | +5.0% | 12.7 t/s，E2E 1715 ms | 與先前 C1 結論一致：對一般問答有害 |
| **Q8_0 draft** | — | 12.2 t/s，E2E 1712 ms | 比 Q4_0 慢（多讀 190 MB/步） |
| **Expert Sharing** | +32.2% | **不適用** | 我們的 12B 是**稠密模型**：`expert 相關張量 = 0`，`ffn` 只有 gate/up/down |
| **NVFP4 KV** | +5.0% | **不適用** | NVFP4 需 Blackwell；Orin 是 **sm_87**，只支援 INT8/INT4 |
| **2-bit Head** | +2.8% | 未測 | 需 `llama-quantize`（目前 build 未含），且增益小、swap 已吃緊 |

### 對照使用者提供的參考表

| 表上技術 | 累積速度 | 表上增益 | 我們的情況 |
|---|---:|---:|---|
| MTP | 54.9 | +96.8% | ✅ **實測 +113~127%（優於表上）** |
| 3-bit | 78.7 | +43.4% | ⏳ 需重壓主模型，會動 EM |
| 2-bit Head | 80.9 | +2.8% | ⏳ 需 llama-quantize |
| Relaxed Verify | 82.1 | +1.5% | ❌ 實測無效 |
| Expert Sharing | 108.5 | +32.2% | ❌ 稠密模型不適用 |
| Adaptive | 113.9 | +5.0% | ❌ 實測有害 |
| NVFP4 KV | 119.6 | +5.0% | ❌ sm_87 不支援 |

> 那張表的累積 2.2× 有 **37.2% 來自兩個我們不能用的技術**（Expert Sharing + NVFP4 KV）。
> 去掉之後，可拿的就是 MTP（已拿）+ 3-bit 量化。

---

## 6. 新的瓶頸：prefill 現在佔 70%

MTP 把 decode 壓下去之後，成本結構改變了：

| 階段 | 基線 | MTP 後 |
|---|---:|---:|
| prefill | 1118 ms（46%） | **1187 ms（70%）** |
| decode | 1302 ms（54%） | 501 ms（30%） |
| 合計 | 2420 ms | 1688 ms |

**下一步槓桿已經從 decode 轉移到 prefill**，而 prefill 只能用「縮短 prompt」解決：
- shots 6 → 4：prefill −22%，E2E −11%（先前已驗證）
- `--swa-full`：prefill −4.4%（已內建）

---

## 7. 最終配方

```bash
# 正確率優先（EM 0.9032 / E2E 1688 ms）
llama-server -m gemma-4-12b-nav-lora-v7-Q4_K_M.gguf \
  -md mtp-gemma-4-12B-it-Q4_0.gguf \
  --spec-type draft-mtp --spec-draft-n-max 5 --spec-draft-n-ubatch 64 \
  -ngl 99 -fa on -c 2048 -b 1024 -ub 256 -t 4 \
  -ctk q8_0 -ctv q8_0 -np 1 --swa-full \
  --host 127.0.0.1 --port 8080
```

**使用端**：仍然只能用 `/completion`（raw LoRA，`/v1/chat/completions` 會回空字串）。

---

## 8. 檔案

| 檔案 | 內容 |
|---|---|
| `mtp/dl/MTP/mtp-gemma-4-12B-it-Q4_0.gguf` | QAT 版 draft（254 MB，實測最快） |
| `mtp/dl/MTP/mtp-gemma-4-12b-it-Q8_0.gguf` | 非 QAT 版 draft（465 MB，較慢） |
| `raw12/nav12_mtp_*.jsonl` | 逐題結果 |
| `raw12/nav12_mtp_*_summary.json` | 各配置彙總 |
| `tg-mtp-final.log` | tegrastats |
| `server-mtp-*.log` | 各配置 server log |
| `/tmp/opencode/enable_swap.sh` | swap 啟用腳本（已歸檔） |
