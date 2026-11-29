# Orin NX 16GB 跑 LLM：從載入到輸出的完整硬體路徑

日期：2026-11-29
硬體：NVIDIA Jetson Orin NX 16GB（MAXN_SUPER / L4T R39.2.2 / CUDA 13.2.86 / llama.cpp 2d8a3250）
資料來源：NVIDIA datasheet **DS-10712-001 v1.5**（2024-12-31）+ 本機實測（`nvidia-smi`、CUDA device props、nsys、自寫 bandwidth kernel、tegrastats）

---

## 0. TL;DR

| 問題 | 答案 |
|---|---|
| 哪個硬體決定 LLM 速度？ | **LPDDR5 的 102.4 GB/s**，不是 100/157 TOPS |
| 100 TOPS 有用嗎？ | **對 batch=1 decode 沒用**。那是 DLA/Tensor Core 跑 CNN、大 batch 的數字 |
| 每個 token 要搬多少？ | **3.023 GB**（4.961GB 檔案 − 1.938GB 只按列取的 PLE） |
| 單流物理上限？ | 102.4 ÷ 3.023 = **33.9 tok/s**（100% 效率）；實測屋頂 **19–22 tok/s** |
| 我們的 31–73 t/s 從哪來？ | **全部是 MTP 投機**，讓同一片權重被更多 token 攤掉 |
| DLA / PVA / NVENC 有參與嗎？ | **完全沒有**。DLA 是固定功能 CNN 引擎，不支援 1-row GEMV + Gemma 的 GELU/RMSNorm 組合 |
| 載入瓶頸？ | **NVMe 2.23 GB/s**（4.96GB / 2.22s），冷啟動到 listening ≈ 14s |

---

## 1. 規格（datasheet 原文）

### 1.1 運算

| 項目 | Orin NX 16GB | MAXN_SUPER |
|---|---|---|
| GPU | 1024 CUDA cores（Ampere）+ **32 Tensor Cores** | — |
| GPU 頻率 | 918 MHz | **1173 MHz** |
| FP32 | 1.88 TFLOPS | 2.40 TFLOPS |
| FP16 | 3.76 TFLOPS | 4.80 TFLOPS |
| INT8（Tensor Core） | 100 TOPS sparse / 50 dense | **157 / 78 TOPS** |
| CPU | 8× Cortex-A78AE v8.2 @ 2GHz（2MB L2 + 4MB L3） | 同 |
| DLA | 2× NVDLA v2.0 @ 614MHz（各 20 TOPS sparse） | 1229 MHz / 80 TOPS |
| PVA | 1× PVA v2.0 @ 1190.4 MHz | 同 |
| NVENC / NVDEC | 1× 4K60 / 1× 8K30 | 同 |

### 1.2 記憶體（最關鍵）

| 項目 | 值 |
|---|---|
| 容量 | 16 GB（2× 8GB） |
| 寬度 | **128-bit** |
| 類型 | LPDDR5 @ 3200 MHz |
| **理論頻寬** | **102.4 GB/s** |
| 架構 | **統一記憶體**（CPU/GPU 實體共用同一片） |

### 1.3 本機實測（CUDA device props）

```
name=Orin   compute_cap=8.7
SM=8   L2=2048 KB   sharedMemPerSM=164 KB   regsPerSM=65536
memTotal=15533 MB   bus=256 bit
unifiedAddressing=1   asyncEngineCount=2   canMapHostMemory=1
maxThreadsPerSM=1536   warpSize=32
```

**`unifiedAddressing=1` 是整份報告的基礎**：沒有獨立 VRAM、沒有 PCIe H2D 傳輸。所謂「載入到 GPU」在 Orin 上是一次 **實體 memcpy**，不是跨通道搬運。

### 1.4 其他

| 項目 | 值 |
|---|---|
| 儲存 | NVMe 0n1（238.5G，/OS 233G 用 180G） |
| 冷讀實測 | **2.23 GB/s**（4.96GB / 2.22s） |
| 熱讀實測 | 3.84 GB/s（page cache） |
| Swap | 0（swappiness 0） |
| 功耗模式 | MAXN_SUPER（40W 上限），實測 20–22W |

---

## 2. 資料流總圖

```
┌─ 階段 0：載入 ─────────────────────────────────────────────┐
│ NVMe ──2.23GB/s──▶ Page Cache ──memcpy──▶ LPDDR5（唯一）  │
│      4.96GB 模型 + 0.061GB draft + KV q8_0                 │
└───────────────────────────────────────────────────────────┘
                            │
        ┌───────────────────┴────────────────────┐
        ▼                                        ▼
   CPU A78AE ×8                            GPU 8 SM
   tokenize / detokenize                   Q4_K GEMV（DP4A）
   HTTP / JSON 序列化                       FlashAttention（Tensor Core）
   argmax 後處理                            RMSNorm / RoPE / GEGLU
        ▲                                        │
        └────────────── response ◀─────────────┘
```

---

## 3. 階段 0：載入（唯一用到 NVMe）

| 步驟 | 硬體 | 實測 |
|---|---|---|
| 1. NVMe → Page Cache | PCIe Gen4 + NVMe | **2.23 GB/s**，4.96GB / 2.22s |
| 2. Page Cache → LPDDR5 | CPU 觸發 page fault | 熱讀 3.84 GB/s |
| 3. `cudaMemcpy` 進 GPU | **同一片 LPDDR5 的 memcpy** | 額外 1–2s |
| 4. KV cache 配置 | LPDDR5 | ctx4096 + q8_0 ≈ 0.5GB |
| 5. CUDA context / module | GPU + 驅動 | fatbin 是 sm_87 native，免 JIT |
| 6. draft 模型 | LPDDR5 | 0.061GB |

**實測：冷啟動到 server listening ≈ 14 秒；熱啟動 10–12 秒。**

這段完全沒用到 GPU 算力（GR3D 接近 0），純 I/O + memcpy。

---

## 4. 階段 1：Prefill（一次處理整段 prompt）

以 lite rules 的 193 token 為例：

| 步驟 | 硬體 | 說明 |
|---|---|---|
| Tokenize | CPU A78AE | 字串 → ID，單執行緒 <1ms |
| Embedding lookup | GPU | 從 262144×2048 表 gather 1 列（~2KB，隨機存取、cache miss） |
| ×42 層 | GPU | 見下表 |
| Sampling | GPU → CPU | argmax over 262144 |

### 每一層的運算與單元

| 運算子 | 使用的單元 | 為什麼 |
|---|---|---|
| RMSNorm | CUDA core | 2048 寬 reduce |
| Q / K / V 投影 | **CUDA core（DP4A INT8 dot）** | Q4_K 權重先量化成 Q8_1，走 DP4A；**不走 Tensor Core** |
| RoPE | CUDA core | elementwise（已與 RMSNorm 融合） |
| FlashAttention | **Tensor Core（FP16 MMA）** | f16 矩陣乘，sm_87 原生支援 |
| O 投影 | CUDA core DP4A | Q4_K |
| gate / up | CUDA core DP4A ×2 | Q4_K |
| GEGLU | CUDA core | gelu + mul（**未融合，獨立 kernel**） |
| down | CUDA core DP4A | Q4_K |
| KV 寫入 | L2 / DRAM | q8_0 |
| PLE | CUDA core | 從 1.938GB 表 gather 1 列 + 55MB proj |

### 實測

| 場景 | prefill |
|---|---:|
| 長 prompt（~1100 token） | **398.8 t/s** |
| nav lite（193 token） | **326–460 ms** |

**Prefill 是 compute-bound**：瓶頸是 8 SM × 128 core 的 DP4A 吞吐，不是頻寬。

---

## 5. 階段 2：Decode（每個 token，全部重點）

### 5.1 每步要讀多少

模型檔 4.961 GB，**不是每步全讀**：

| 部分 | 大小 | 每步讀嗎 | 原因 |
|---|---:|---|---|
| transformer 權重 `blk.*` | 2.591 GB | ✅ | 42 層全部要過 |
| `per_layer_token_embd`（PLE） | 1.938 GB | ❌ | 每層只 gather 1 列 |
| `token_embd`（tied lm_head） | 0.377 GB | ✅ | 輸出層要完整矩陣 |
| `per_layer_model_proj` | 0.055 GB | ✅ | |
| **每步實際串流** | **≈ 3.023 GB** | | |

> 用檔案大小（4.961）算頻寬會高估 64%。這點很重要。

### 5.2 硬體做了什麼

1. Embedding gather 1 列（~2KB，隨機）
2. 42 層 × (RMSNorm → QKV GEMV → RoPE → FA → O GEMV → gate/up GEMV → GEGLU → down GEMV)
   - 每個 GEMV 都是「整片權重從 LPDDR5 灌進 SM」，**batch=1 沒有資料重用**
   - 全部走 **CUDA core 的 DP4A**；Tensor Core 幾乎吃不到（M 維=1，MMA tile 填不滿）
3. lm_head：0.377 GB → 262144 logits
4. argmax

### 5.3 Roofline

```
t_step   = 3.023 GB / 有效頻寬
有效頻寬 = 57–66 GB/s（實測：唯讀 57.3、D2D copy 66.4）
t_step   ≈ 46–53 ms  →  19–22 步/秒
```

**單流 decode 物理上限 = 102.4 / 3.023 = 33.9 tok/s（100% 效率）**
**實測屋頂 = 19–22 tok/s（56–65% 效率）**

對照：關掉 MTP 實測 **12.8 t/s**（單流），為屋頂的 58–67%。

### 5.4 MTP 如何突破上限

```
tok/s = (1 + accept × n) / t_step
```

| 場景 | n | accept | tokens/step | 預測 | 實測 |
|---|---:|---:|---:|---:|---:|
| 自由長文 | 5 | 0.195 | 1.98 | 38 | **26** |
| 自由長文 | 3 | 0.294 | 1.88 | 36 | **26.9** |
| canonical JSON | 8 | 0.750 | 7.00 | 67 | **68–80** |

**它不是讓 GPU 變快，是讓同一片 3.02GB 權重被更多 token 攤掉。**
這就是為什麼 JSON 能到 70–80、自由長文只有 26。

### 5.5 n-max 對不同輸出的影響（實測）

| n-max | 自由長文 | canonical JSON | 說明 |
|---:|---:|---:|---|
| 1 | 16.8 | — | 等於關投機 |
| 2 | 18.2 | — | |
| 3 | 26.9 | 45.6 | 短答最佳 |
| 4 | 31.0 | — | |
| **5** | **26.0** | **60.2** | **一般問答最佳** |
| 6 | 29.1 | — | |
| 8 | 18.9 | **68–80** | JSON 最佳，一般輸出最差 |

> 同一 config 跨 session 有 ±20% 變異（未鎖頻、EMC/GPU boost 進入時機不同）。
> 上表為多 session 合併中位數；**結論只看同 session 的 paired 比較**。

---

## 6. 階段 3：輸出

| 步驟 | 硬體 | 時間 |
|---|---|---|
| argmax（262144 logits） | GPU → CPU | <1ms |
| Detokenize | CPU A78AE | <1ms |
| 組 JSON / SSE | CPU | <1ms |
| HTTP 回應 → 瀏覽器 | 網路 / 前端 | 數 ms |

實測 E2E 與 decode 的差值都在這個量級（例如 nav 9 token：decode 224ms + prefill 326ms ≈ E2E 550ms）。

---

## 7. 哪些硬體完全沒參與

| 引擎 | 用了嗎 | 原因 |
|---|---|---|
| **2× DLA v2.0** | ❌ | 固定功能 CNN 引擎（conv / deconv / pool / LRN / fc）。不支援 1-row GEMV、不支援 Gemma 的 GELU + RMSNorm + RoPE 組合。llama.cpp 也沒有 DLA backend（只有 openvino） |
| **PVA v2.0** | ❌ | CV 專用（Harris / stereo / filter loop），與 LLM 無關 |
| **NVENC / NVDEC** | ❌ | 影像編解碼 |
| **Tensor Cores** | ⚠️ 部分 | 只有 FlashAttention 吃得到。Q4_K 的 GEMV 走 DP4A，M=1 填不滿 MMA tile |
| **100 / 157 TOPS** | ❌ | 那是 DLA + Tensor Core 跑 CNN / 大 batch 的峰值，**與 batch=1 decode 無關** |

**結論：對 LLM decode，這顆晶片唯一有效的規格是 102.4 GB/s 這條 LPDDR5。**

---

## 8. 用實測驗證整條鏈

| 量 | 值 | 對照 |
|---|---|---|
| 每步串流 | 3.023 GB | 4.961 − 1.938（PLE） |
| 實測頻寬 | 57.3 GB/s（唯讀） | 102.4 的 56% |
| 預測單流上限 | 19.0 t/s | 實測關 MTP 12.8（67%） |
| 自由長文 n5 | 26.0 t/s | 投機 1.98× |
| JSON n8 | 68–80 t/s | 投機 7.0× |
| 功耗 | 20.4–22.3 W | 25W 模組內，未觸發 40W |
| 溫度 | 71–73 °C | 無降頻 |
| RAM | 峰值 10.3–10.4 GB | 15.5GB 內，無 swap |

---

## 9. 為什麼不是幾百 tok/s

1. **單流 decode 物理上限 33.9 tok/s**（102.4 ÷ 3.023），實測屋頂 19–22。
2. 我們的 26–80 t/s **全部是 MTP 投機撐出來的**，本質是攤薄權重讀取。
3. 網路上「幾百 tok/s」的來源：
   - **RTX 5090**：1792 GB/s（我們的 17.5 倍）→ Llama 2 7B Q4 290–300 t/s
   - **DGX Spark**：273 GB/s → Llama 3.1 8B 38 t/s
   - **Mac Studio M5 Max**：900+ GB/s → 120 t/s
   - **MLPerf concurrency 8 → 226 / 304 t/s**：那是**批次總和**，不是單使用者速度
4. 要再上去只有三條路：
   - **提高接受率**（唯一軟體可行：用 MTP 自己訓練的 draft head）
   - **降低每 token 主動位元組**（MoE / 更低量化，但我們不能換模型）
   - **換硬體**（頻寬是唯一硬牆）

---

## 10. 資料來源

- NVIDIA, *Jetson Orin NX Series Modules Data Sheet*, DS-10712-001 v1.5, 2024-12-31
  - §2.1.1 Compute Features（GPU / DLA / MAXN_SUPER 頻率與 TOPS）
  - §2.2 PVA and DLA Cluster
  - §2.4 Memory Subsystem（16GB 128-bit LPDDR5、3200MHz、102 GB/s）
  - §2.12 DLA（固定功能 CNN 引擎的支援範圍）
  - §2.13 PVA
- 本機實測：`nvidia-smi`、CUDA device props、`/sys/devices/system/cpu/cpu0/cache`、
  `dd` 冷/熱讀、自寫 CUDA bandwidth kernel（唯讀 57.3 / D2D 66.4 GB/s）、
  `tegrastats`、nsys `cuda_gpu_kern_sum`